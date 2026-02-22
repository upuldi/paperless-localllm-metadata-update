import requests
import json

PAPERLESS_URL = "https://XXXX.XXX.XXXX"
API_KEY = "XXXXXXX"

headers = {"Authorization": f"Token {API_KEY}"}

def get_or_create_correspondent(name):
    response = requests.get(
        f"{PAPERLESS_URL}/api/correspondents/",
        headers=headers,
        params={"name__iexact": name}
    )
    results = response.json()["results"]
    if results:
        return results[0]["id"]
    response = requests.post(
        f"{PAPERLESS_URL}/api/correspondents/",
        headers=headers,
        json={
            "name": name,
            "permissions": {
                "view": {"users": [], "groups": []},
                "change": {"users": [], "groups": []}
            }
        }
    )
    print(f"  Created new correspondent: {name}")
    return response.json()["id"]

def get_or_create_document_type(name):
    response = requests.get(
        f"{PAPERLESS_URL}/api/document_types/",
        headers=headers,
        params={"name__iexact": name}
    )
    results = response.json()["results"]
    if results:
        return results[0]["id"]
    response = requests.post(
        f"{PAPERLESS_URL}/api/document_types/",
        headers=headers,
        json={
            "name": name,
            "permissions": {
                "view": {"users": [], "groups": []},
                "change": {"users": [], "groups": []}
            }
        }
    )
    print(f"  Created new document type: {name}")
    return response.json()["id"]

def get_or_create_tag(name):
    response = requests.get(
        f"{PAPERLESS_URL}/api/tags/",
        headers=headers,
        params={"name__iexact": name}
    )
    results = response.json()["results"]
    if results:
        print(f"  Found existing tag: {name} (id: {results[0]['id']})")
        return results[0]["id"]
    response = requests.post(
        f"{PAPERLESS_URL}/api/tags/",
        headers=headers,
        json={
            "name": name,
            "is_inbox_tag": False,
            "permissions": {
                "view": {"users": [], "groups": []},
                "change": {"users": [], "groups": []}
            }
        }
    )
    new_tag = response.json()
    print(f"  Created new tag: {name} (id: {new_tag.get('id')})")
    return new_tag["id"]

def apply_to_document(doc_id, suggestion, original_tags):
    patch_data = {}

    if suggestion.get("suggested_correspondent"):
        cid = get_or_create_correspondent(suggestion["suggested_correspondent"])
        patch_data["correspondent"] = cid

    if suggestion.get("suggested_document_type"):
        dtid = get_or_create_document_type(suggestion["suggested_document_type"])
        patch_data["document_type"] = dtid

    if suggestion.get("suggested_title"):
        patch_data["title"] = suggestion["suggested_title"]

    if suggestion.get("suggested_tags"):
        tag_ids = list(original_tags)
        for tag_name in suggestion["suggested_tags"]:
            tid = get_or_create_tag(tag_name)
            if tid not in tag_ids:
                tag_ids.append(tid)
        patch_data["tags"] = tag_ids

    if not patch_data:
        print("  Nothing to apply.")
        return

    print(f"  Sending patch data: {patch_data}")

    response = requests.patch(
        f"{PAPERLESS_URL}/api/documents/{doc_id}/",
        headers=headers,
        json=patch_data
    )

    if response.status_code == 200:
        print(f"  Successfully updated [{doc_id}]")
    else:
        print(f"  Failed: {response.status_code} - {response.text}")

def main():
    with open("suggestions_all.json") as f:
        results = json.load(f)

    print(f"Loaded {len(results)} suggestions\n")

    for item in results:
        doc_id = item["id"]
        original_title = item["original_title"]
        suggestion = item["suggestion"]

        if "error" in suggestion:
            print(f"Skipping [{doc_id}] {original_title} - LLM failed to parse")
            continue

        print(f"\n[{doc_id}] {original_title}")
        print(f"  Correspondent: {suggestion.get('suggested_correspondent')}")
        print(f"  Type:          {suggestion.get('suggested_document_type')}")
        print(f"  Title:         {suggestion.get('suggested_title')}")
        print(f"  Tags:          {suggestion.get('suggested_tags')}")

        doc_response = requests.get(
            f"{PAPERLESS_URL}/api/documents/{doc_id}/",
            headers=headers
        )
        original_tags = doc_response.json().get("tags", [])

        apply_to_document(doc_id, suggestion, original_tags)

    print("\nAll done!")

main()