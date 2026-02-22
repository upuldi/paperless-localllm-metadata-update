import requests
import json

print("Script started...")

PAPERLESS_URL = "https://XXXX.XXX.XXX"
API_KEY = "XXXXXXX"
OLLAMA_MODEL = "llama3.1:8b"
BATCH_SIZE = 10

headers = {"Authorization": f"Token {API_KEY}"}

def get_unassigned_documents(page=1):
    # Fetch documents where correspondent OR document type is missing
    response = requests.get(
        f"{PAPERLESS_URL}/api/documents/",
        headers=headers,
        params={
            "correspondent__isnull": "true",
            "page": page,
            "page_size": BATCH_SIZE
        }
    )
    print(f"  Status: {response.status_code} | Length: {len(response.text)}")
    if not response.text:
        print("  Empty response received!")
        return {"count": 0, "results": []}

    data = response.json()

    # Also fetch documents missing document type and merge, deduplicating by id
    response2 = requests.get(
        f"{PAPERLESS_URL}/api/documents/",
        headers=headers,
        params={
            "document_type__isnull": "true",
            "page": page,
            "page_size": BATCH_SIZE
        }
    )
    data2 = response2.json() if response2.text else {"count": 0, "results": []}

    # Merge and deduplicate
    seen_ids = {doc["id"] for doc in data["results"]}
    for doc in data2["results"]:
        if doc["id"] not in seen_ids:
            data["results"].append(doc)
            seen_ids.add(doc["id"])

    # Use the higher count
    data["count"] = max(data["count"], data2.get("count", 0))
    return data

def get_document_detail(doc_id):
    response = requests.get(f"{PAPERLESS_URL}/api/documents/{doc_id}/", headers=headers)
    return response.json()

def get_correspondents():
    response = requests.get(f"{PAPERLESS_URL}/api/correspondents/?page_size=100", headers=headers)
    return [c["name"] for c in response.json()["results"]]

def get_document_types():
    response = requests.get(f"{PAPERLESS_URL}/api/document_types/?page_size=100", headers=headers)
    return [d["name"] for d in response.json()["results"]]

def get_tags():
    response = requests.get(f"{PAPERLESS_URL}/api/tags/?page_size=100", headers=headers)
    return {t["id"]: t["name"] for t in response.json()["results"]}

def analyse_document(doc, correspondents, doc_types, tag_map):
    content_preview = (doc.get("content") or "")[:2000]
    tag_names = [tag_map.get(tid, "unknown") for tid in doc.get("tags", [])]

    # Tell the model what's already assigned so it doesn't overwrite unnecessarily
    current_correspondent = doc.get("correspondent")
    current_doc_type = doc.get("document_type")

    prompt = f"""You are helping organise a personal document archive.
Analyse this document and suggest missing metadata.

DOCUMENT METADATA:
- Title: {doc['title']}
- Created: {doc.get('created', 'unknown')}
- Current tags: {', '.join(tag_names) if tag_names else 'none'}
- Current correspondent: {'already assigned - do not change' if current_correspondent else 'NOT assigned - please suggest one'}
- Current document type: {'already assigned - do not change' if current_doc_type else 'NOT assigned - please suggest one'}

IMPORTANT RULES:
- Always extract meaningful words from the document TITLE as tags (e.g. "Mother Photo Id" -> tags: mother, photo, id)
- If the title contains a company or organisation name and correspondent is not assigned, use that as the correspondent
- For personal documents belonging to a family member, add their relationship as a tag (e.g. mother, father, spouse)
- Prefer reusing existing tags over creating new ones

DOCUMENT CONTENT:
{content_preview}

EXISTING CORRESPONDENTS (prefer these if they match, otherwise suggest a new one):
{', '.join(correspondents) if correspondents else 'none yet'}

EXISTING DOCUMENT TYPES (prefer these if they match, otherwise suggest a new one):
{', '.join(doc_types) if doc_types else 'none yet'}

EXISTING TAGS (prefer these if they match, otherwise suggest new ones):
{', '.join(tag_map.values()) if tag_map else 'none yet'}

Reply in this exact JSON format only, no other text:
{{
  "suggested_correspondent": "name or null",
  "suggested_document_type": "type or null",
  "suggested_title": "better title or null",
  "suggested_tags": ["tag1", "tag2"],
  "confidence": "high/medium/low",
  "reasoning": "brief explanation"
}}"""

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False
        }
    )

    try:
        content = response.json()["message"]["content"]
        start = content.index("{")
        end = content.rindex("}") + 1
        return json.loads(content[start:end])
    except:
        return {"error": "Failed to parse", "raw": response.json()["message"]["content"]}

def main():
    # Get total count first
    data = get_unassigned_documents(page=1)
    total = data["count"]
    total_pages = (total + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"Total documents needing attention: {total} across {total_pages} pages\n")

    # Load system metadata once
    print("Loading system metadata...")
    correspondents = get_correspondents()
    doc_types = get_document_types()
    tag_map = get_tags()
    print(f"Found {len(correspondents)} correspondents, {len(doc_types)} doc types, {len(tag_map)} tags\n")

    all_results = []

    for page in range(1, total_pages + 1):
        print(f"\n{'='*60}")
        print(f"Processing page {page} of {total_pages}...")
        print(f"{'='*60}")

        data = get_unassigned_documents(page=page)
        docs = data["results"]

        for doc_summary in docs:
            doc = get_document_detail(doc_summary["id"])
            print(f"\nAnalysing: [{doc['id']}] {doc['title']}")
            print(f"  Missing: {'correspondent ' if not doc.get('correspondent') else ''}{'document_type' if not doc.get('document_type') else ''}")

            suggestion = analyse_document(doc, correspondents, doc_types, tag_map)

            print(f"  Correspondent: {suggestion.get('suggested_correspondent')}")
            print(f"  Type:          {suggestion.get('suggested_document_type')}")
            print(f"  Title:         {suggestion.get('suggested_title')}")
            print(f"  Tags:          {suggestion.get('suggested_tags')}")
            print(f"  Confidence:    {suggestion.get('confidence')}")

            all_results.append({
                "id": doc["id"],
                "original_title": doc["title"],
                "has_correspondent": bool(doc.get("correspondent")),
                "has_document_type": bool(doc.get("document_type")),
                "suggestion": suggestion
            })

        # Save after every page
        with open("suggestions_all.json", "w") as f:
            json.dump(all_results, f, indent=2)
        print(f"\nProgress saved — {len(all_results)} documents processed so far")

    print(f"\nAll done! {len(all_results)} documents saved to suggestions_all.json")

main()