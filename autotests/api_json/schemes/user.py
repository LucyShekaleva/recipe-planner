register_user_schema = {
    "type": "object",
    "properties": {
        "id": {"type": "integer"},
        "username": {"type": "string"}

    },
    "required": ["id", "username"],
    "additionalProperties": False
}
