import uuid


class MemoryStorage:
    def __init__(self):
        self.objects = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = (content, content_type)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def signed_url(self, key: str, expires_seconds: int = 300) -> str:
        if key not in self.objects:
            raise KeyError("Object does not exist")
        return f"/recordings/object/{uuid.uuid4().hex}?key={key}&expires={expires_seconds}"


memory_storage = MemoryStorage()
