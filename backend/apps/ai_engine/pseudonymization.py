import json
import os
from cryptography.fernet import Fernet, InvalidToken


class MappingEncryptionUnavailable(RuntimeError):
    pass


def get_cipher():
    key = (
        os.getenv('AI_MAPPING_ENCRYPTION_KEY_CURRENT', '').strip()
        or os.getenv('AI_MAPPING_ENCRYPTION_KEY', '').strip()
    )
    if not key:
        raise MappingEncryptionUnavailable('PSEUDONYMIZATION_DISABLED')
    try:
        return Fernet(key.encode('ascii'))
    except (ValueError, UnicodeEncodeError) as exc:
        raise MappingEncryptionUnavailable('PSEUDONYMIZATION_DISABLED') from exc


def encrypt_mapping(mapping: dict) -> bytes:
    cipher = get_cipher()
    return cipher.encrypt(json.dumps(mapping, sort_keys=True).encode('utf-8'))


def decrypt_with_rotation(encrypted_mapping: bytes) -> dict:
    keys = [
        os.getenv('AI_MAPPING_ENCRYPTION_KEY_CURRENT', '').strip(),
        os.getenv('AI_MAPPING_ENCRYPTION_KEY_PREVIOUS_1', '').strip(),
        os.getenv('AI_MAPPING_ENCRYPTION_KEY_PREVIOUS_2', '').strip(),
        os.getenv('AI_MAPPING_ENCRYPTION_KEY', '').strip(),
    ]
    keys = [key for index, key in enumerate(keys) if key and key not in keys[:index]]
    if not keys:
        raise MappingEncryptionUnavailable('PSEUDONYMIZATION_DISABLED')
    for key in keys:
        try:
            payload = Fernet(key.encode('ascii')).decrypt(bytes(encrypted_mapping))
            value = json.loads(payload.decode('utf-8'))
            if isinstance(value, dict):
                return value
        except (InvalidToken, ValueError, UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise MappingEncryptionUnavailable('MAPPING_RESTORE_FAILED')


def decrypt_mapping(encrypted_mapping: bytes) -> dict:
    cipher = get_cipher()
    try:
        payload = cipher.decrypt(bytes(encrypted_mapping))
        value = json.loads(payload.decode('utf-8'))
    except (InvalidToken, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise MappingEncryptionUnavailable('MAPPING_RESTORE_FAILED') from exc
    if not isinstance(value, dict):
        raise MappingEncryptionUnavailable('MAPPING_RESTORE_FAILED')
    return value
