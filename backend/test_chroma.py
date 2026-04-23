from django.conf import settings
import chromadb

chroma_client = chromadb.HttpClient(host='chromadb', port=8000)

# xem tất cả collections
collection = chroma_client.get_collection(name="my_course_documents")


#collection.delete(where={"document_id": i})

print("📦 Collections:", collection)

# đếm số vector
print("🔢 Total vectors:", collection.count())

# test lấy theo document_id
doc_id = 1  # đổi id bạn muốn test

results = collection.get(where={"document_id": doc_id})

# print("🔍 Query result:")
# print(results)
data = collection.get(include=["metadatas"])

for m in data["metadatas"]:
    print(m, type(m))

print("\n")

doc_ids = set()

for m in data["metadatas"]:
    doc_ids.add(m["document_id"])

print(doc_ids)


