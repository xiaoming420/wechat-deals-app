def is_duplicate(source_url: str, existing_urls: set) -> bool:
    """检查 source_url 是否已在已存在的 URL 集合中。"""
    return source_url in existing_urls
