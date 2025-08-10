import sqlite3

# Chroma DB persist_directory에 있는 sqlite 파일 경로
db_path = "C:\\Temp\\todo-rag-agent\\chroma_db\\chroma.sqlite3"

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 테이블 목록 확인 (선택 사항)
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
print("Tables:", cursor.fetchall())

# Embeddings 개수 확인
cursor.execute("SELECT COUNT(*) FROM embeddings;")
count = cursor.fetchone()[0]
print(f"총 embedding 개수: {count}")

conn.close()
