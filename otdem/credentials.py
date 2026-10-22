"""Current-user Windows generic credential; no plaintext persistence."""
import ctypes
from ctypes import wintypes
import os

from .client import DownloadError

TARGET = "OpenTopographyDEMDownloader/ArcGISPro/APIKey"


class CredentialError(DownloadError):
    pass


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


def _api():
    if os.name != "nt":
        raise CredentialError("Saved API keys require Windows Credential Manager.")
    api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    pointer = ctypes.POINTER(_CREDENTIAL)
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(pointer)]
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = [pointer, wintypes.DWORD]
    api.CredWriteW.restype = wintypes.BOOL
    api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    api.CredDeleteW.restype = wintypes.BOOL
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    return api


def read_key():
    api = _api()
    pointer = ctypes.POINTER(_CREDENTIAL)()
    if not api.CredReadW(TARGET, 1, 0, ctypes.byref(pointer)):
        if ctypes.get_last_error() == 1168:
            raise CredentialError("No OpenTopography API key is saved. Run Manage API Key first.")
        raise CredentialError("Windows could not read the saved API key. Run Manage API Key under the same Windows account.")
    try:
        key = ctypes.string_at(pointer.contents.CredentialBlob, pointer.contents.CredentialBlobSize).decode("utf-16-le")
        if not key:
            raise CredentialError("The saved key is empty. Replace it using Manage API Key.")
        return key
    except UnicodeError:
        raise CredentialError("The saved key is unreadable. Replace it using Manage API Key.") from None
    finally:
        api.CredFree(pointer)


def save_key(key):
    key = key.strip()
    if len(key) < 5 or any(character.isspace() for character in key):
        raise CredentialError("Enter an API key of at least five characters without whitespace.")
    encoded = key.encode("utf-16-le")
    if len(encoded) > 2560:
        raise CredentialError("The API key is too long for Windows Credential Manager.")
    buffer = (ctypes.c_ubyte * len(encoded)).from_buffer_copy(encoded)
    credential = _CREDENTIAL()
    credential.Type = 1  # CRED_TYPE_GENERIC
    credential.TargetName = TARGET
    credential.Comment = "OpenTopography DEM Downloader for ArcGIS Pro"
    credential.CredentialBlobSize = len(encoded)
    credential.CredentialBlob = buffer
    credential.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE: current user, across logons
    credential.UserName = "OpenTopography"
    try:
        if not _api().CredWriteW(ctypes.byref(credential), 0):
            raise CredentialError("Windows could not save the API key.")
    finally:
        ctypes.memset(buffer, 0, len(encoded))


def remove_key():
    if not _api().CredDeleteW(TARGET, 1, 0) and ctypes.get_last_error() != 1168:
        raise CredentialError("Windows could not remove the saved API key.")
