"""Publish only a fully written HTML report without replacing any existing file."""

import errno
import os
import tempfile
from pathlib import Path

from .plan import Invalid


def save_new_text(path: Path, text: str, *, encoding="utf-8", newline="\n",
                  unsupported_code=None) -> None:
    # Use the destination filesystem. Readers must never see a partial final file.
    stream = tempfile.NamedTemporaryFile(mode="w", encoding=encoding, newline=newline,
                                         dir=path.parent, prefix=".windowproof-",
                                         suffix=".tmp", delete=False)
    staged = Path(stream.name)
    try:
        with stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            # On Windows rename fails if the destination exists.
            os.rename(staged, path)
        else:
            # POSIX rename would overwrite a concurrent writer. Link atomically instead.
            try:
                os.link(staged, path)
            except OSError as exc:
                if exc.errno in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
                    if unsupported_code is not None:
                        raise Invalid(unsupported_code) from exc
                raise
    finally:
        staged.unlink(missing_ok=True)


def save_html(path: Path, page: str) -> None:
    save_new_text(path, page, encoding="utf-8", newline="\n",
                  unsupported_code="html_unsupported")
