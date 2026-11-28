def read(data):
    """Text and Markdown already say where their code is."""
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n"), []
