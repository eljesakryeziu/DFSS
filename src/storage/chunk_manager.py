class ChunkManager:
    CHUNK_SIZE = 8_000_000  # 8 MB

    @staticmethod
    def split_file(file):
        index = 0

        while True:
            chunk = file.read(ChunkManager.CHUNK_SIZE)

            if not chunk:
                break

            yield index, chunk
            index += 1

    @staticmethod
    def merge_chunks(chunks, output_file):
        for chunk in chunks:
            output_file.write(chunk)