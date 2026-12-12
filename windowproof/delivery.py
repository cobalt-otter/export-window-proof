"""Publish only a fully written HTML report without replacing any existing file."""

import errno
import os
import tempfile
from pathlib import Path

from .plan import Invalid


def save_html(path: Path, page: str) -> None:
    # Use the destination filesystem. Readers must never see a partial final file.
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=".windowproof-",
                                         suffix=".tmp", delete=False)
    staged = Path(stream.name)
    try:
        with stream:
            stream.write(page)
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
                    raise Invalid("html_unsupported") from exc
                raise
    finally:
        staged.unlink(missing_ok=True)
