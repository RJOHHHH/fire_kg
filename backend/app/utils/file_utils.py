import hashlib
import io
import os
import uuid
import zipfile
import aiofiles


ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}
MIME_TO_EXT = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
}
PERMISSIVE_MIME_TYPES = {"", "application/octet-stream", "binary/octet-stream"}


def get_file_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"不支持的文件类型: {ext}，支持: {', '.join(ALLOWED_EXTENSIONS)}")
    return ext


def validate_upload_file(
    filename: str,
    content_type: str | None,
    content: bytes,
    max_size_bytes: int,
) -> str:
    """Validate uploaded document type, size, MIME and lightweight file signature."""
    file_type = get_file_type(filename)
    if not content:
        raise ValueError("文件内容为空")
    if max_size_bytes <= 0:
        raise ValueError("上传大小限制配置无效")
    if len(content) > max_size_bytes:
        size_mb = max_size_bytes / 1024 / 1024
        raise ValueError(f"文件过大，最大允许 {size_mb:.0f} MB")

    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    expected_ext = MIME_TO_EXT.get(normalized_mime)
    if normalized_mime not in PERMISSIVE_MIME_TYPES and expected_ext != file_type:
        raise ValueError("文件 MIME 类型与扩展名不匹配")

    if file_type == "pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("PDF 文件头校验失败")
    if file_type == "docx":
        if not zipfile.is_zipfile(io.BytesIO(content)):
            raise ValueError("DOCX 文件结构校验失败")
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise ValueError("DOCX 文件结构校验失败")
    if file_type == "txt":
        sample = content[:4096]
        if sample and sample.count(b"\x00") / len(sample) > 0.05:
            raise ValueError("TXT 文件疑似二进制内容")

    return file_type


def generate_doc_id() -> str:
    return uuid.uuid4().hex[:16]


def compute_file_hash(content: bytes) -> str:
    """Compute SHA256 hex digest of file bytes."""
    return hashlib.sha256(content).hexdigest()


def _sanitize_filename(filename: str) -> str:
    return os.path.basename(filename).replace("..", "").strip()[:180]


async def save_upload_file(upload_dir: str, content: bytes, filename: str) -> str:
    os.makedirs(upload_dir, exist_ok=True)
    safe_name = _sanitize_filename(filename)
    if not safe_name:
        raise ValueError("无效的文件名")
    unique_name = f"{generate_doc_id()}_{safe_name}"
    file_path = os.path.join(upload_dir, unique_name)
    file_path = os.path.realpath(file_path)
    upload_dir_real = os.path.realpath(upload_dir)
    if not file_path.startswith(upload_dir_real + os.sep):
        raise ValueError("非法的文件路径")
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)
    return file_path
