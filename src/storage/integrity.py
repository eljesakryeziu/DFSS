import hashlib
import hmac


class Integrity:

    @staticmethod
    def checksum(data):
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def verify(data, expected_checksum):
        return hmac.compare_digest(
            Integrity.checksum(data),
            expected_checksum
        )