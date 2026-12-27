"""Validation and non-overwriting publication of local downloads."""
import os
import re
import tempfile


def local_path(value):
    if not isinstance(value, str) or not os.path.isabs(value) or '\0' in value:
        raise ValueError('请选择本机的绝对目录路径')
    if value.replace('\\', '/').startswith('//'):
        raise ValueError('不支持网络共享或设备路径')
    if os.name == 'nt':
        if not re.match(r'^[a-zA-Z]:[\\/]', value) or ':' in value[2:]:
            raise ValueError('请选择本地磁盘上的绝对路径')
        import ctypes
        # Ignore offline/mapped network drives before touching any files.
        if ctypes.windll.kernel32.GetDriveTypeW(value[:2] + '\\') not in (2, 3, 6):
            raise ValueError('请选择已连接的本地磁盘')
    return os.path.normpath(value)


def checked_dir(value, *, probe=False):
    """Only existing local folders, without symlink/junction redirection."""
    try:
        path = local_path(value)
        if os.path.normcase(os.path.realpath(path)) != os.path.normcase(path):
            raise ValueError('请选择实际目录，不能使用链接或重定向目录')
        if not os.path.isdir(path):
            raise ValueError('下载目录不存在，请先创建目录或重新选择')
        if probe:
            with tempfile.NamedTemporaryFile(dir=path, prefix='.soundtrack-', suffix='.tmp'):
                pass
        return path
    except OSError as exc:
        raise ValueError('无法写入下载目录，请检查目录和权限') from exc


def source_dir(root, source):
    root = checked_dir(root)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', source):
        raise ValueError('音乐源目录名称无效')
    folder = os.path.join(root, source)
    try:
        os.mkdir(folder)
    except FileExistsError:
        pass
    return checked_dir(folder)


def publish(temp, path):
    """Publish a complete file without overwriting an existing file or another task."""
    checked_dir(os.path.dirname(path))
    stem, suffix = os.path.splitext(path)
    for n in range(1, 10001):
        target = path if n == 1 else f'{stem} ({n}){suffix}'
        try:
            if os.name == 'nt':
                os.rename(temp, target)  # Windows rename fails if target already exists.
            else:
                os.link(temp, target)  # POSIX rename replaces the destination.
            return target
        except FileExistsError:
            continue
    raise FileExistsError('同名文件过多，请更换下载目录')
