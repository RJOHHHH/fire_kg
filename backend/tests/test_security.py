import io
import zipfile

import pytest
from fastapi import HTTPException

from app.api.security import require_api_token
from app.config import Settings, settings
from app.utils.file_utils import validate_upload_file


def _minimal_docx_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types />")
        zf.writestr("word/document.xml", "<document />")
    return buffer.getvalue()


def test_validate_upload_file_accepts_txt():
    file_type = validate_upload_file(
        filename="case.txt",
        content_type="text/plain",
        content="涉火涉爆案件资料".encode("utf-8"),
        max_size_bytes=1024,
    )

    assert file_type == "txt"


def test_validate_upload_file_rejects_mime_mismatch():
    with pytest.raises(ValueError, match="MIME"):
        validate_upload_file(
            filename="case.pdf",
            content_type="text/plain",
            content=b"%PDF-1.7\nbody",
            max_size_bytes=1024,
        )


def test_validate_upload_file_rejects_oversized_content():
    with pytest.raises(ValueError, match="文件过大"):
        validate_upload_file(
            filename="case.txt",
            content_type="text/plain",
            content=b"abc",
            max_size_bytes=2,
        )


def test_validate_upload_file_rejects_bad_pdf_signature():
    with pytest.raises(ValueError, match="PDF"):
        validate_upload_file(
            filename="case.pdf",
            content_type="application/pdf",
            content=b"not a pdf",
            max_size_bytes=1024,
        )


def test_validate_upload_file_accepts_docx_structure():
    file_type = validate_upload_file(
        filename="case.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content=_minimal_docx_bytes(),
        max_size_bytes=4096,
    )

    assert file_type == "docx"


@pytest.mark.asyncio
async def test_require_api_token_accepts_matching_token():
    old_token = settings.app_api_token
    settings.app_api_token = "secret-token"
    try:
        await require_api_token("secret-token")
    finally:
        settings.app_api_token = old_token


@pytest.mark.asyncio
async def test_require_api_token_rejects_invalid_token():
    old_token = settings.app_api_token
    settings.app_api_token = "secret-token"
    try:
        with pytest.raises(HTTPException) as exc:
            await require_api_token("wrong-token")
        assert exc.value.status_code == 401
    finally:
        settings.app_api_token = old_token


def test_security_warnings_flag_default_risks():
    unsafe = Settings(
        app_api_token="",
        debug=True,
        neo4j_password="password",
        cors_allow_origins="*",
        max_upload_size_mb=20,
    )

    warnings = unsafe.security_warnings
    assert any("APP_API_TOKEN" in item for item in warnings)
    assert any("DEBUG" in item for item in warnings)
    assert any("Neo4j" in item for item in warnings)
    assert any("CORS" in item for item in warnings)
