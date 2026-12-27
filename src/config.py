import os

# Folderi i të dhënave. Testet e ndryshojnë me DFSS_STORAGE_DIR që të mos
# preken databazat dhe skedarët realë.
STORAGE_DIR = os.environ.get("DFSS_STORAGE_DIR", "storage")


def data_path(name):
    return os.path.join(STORAGE_DIR, name)
