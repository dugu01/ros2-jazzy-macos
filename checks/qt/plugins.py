"""Let Qt enumerate plug-ins when the supplied build tree has UF_HIDDEN flags."""
import os
from pathlib import Path
import stat

prefix = Path(__file__).resolve().parents[2] / '.pixi/envs/default'
plugins = prefix / 'plugins'
if not (plugins / 'platforms/libqcocoa.dylib').is_file():
    raise SystemExit('The locked Qt Cocoa plugin is missing')
for item in [plugins, *plugins.rglob('*')]:
    if item.is_symlink() or not (item.is_dir() or item.suffix == '.dylib'):
        continue
    st = item.stat()
    if st.st_flags & stat.UF_HIDDEN:
        if item.is_file() and st.st_nlink > 1:
            # Preserve any other environments sharing this file.
            import shutil
            import tempfile
            with tempfile.NamedTemporaryFile(dir=item.parent, delete=False) as tmp:
                with item.open('rb') as src:
                    shutil.copyfileobj(src, tmp)
            os.chmod(tmp.name, stat.S_IMODE(st.st_mode))
            os.replace(tmp.name, item)
        os.chflags(item, st.st_flags & ~stat.UF_HIDDEN)
