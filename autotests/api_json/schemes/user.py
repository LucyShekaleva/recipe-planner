register_user_schema = {
    "type": "object",
    "properties": {
        "id": {"type": "integer"},
        "username": {"type": "string"},
        "role": {"type": "string"}
    },
    "required": ["id", "username", "role"],
    "additionalProperties": False
}
