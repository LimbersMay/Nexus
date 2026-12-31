import logging
import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from send2trash import send2trash

logger = logging.getLogger("nexus.files")


class FileOperations(ABC):
    """
    The only place where files are moved or removed.
    The sorter and the auditor make the same decisions in a dry run, only this piece changes.
    """

    def __init__(self):
        self.moved_count = 0

    @abstractmethod
    def exists(self, path: Path) -> bool:
        pass

    @abstractmethod
    def make_folder(self, path: Path) -> None:
        pass

    @abstractmethod
    def move(self, source: Path, destination: Path) -> None:
        pass

    @abstractmethod
    def trash(self, path: Path, reason: str) -> None:
        pass

    @abstractmethod
    def delete(self, path: Path, reason: str) -> None:
        pass

    def get_available_path(self, path: Path) -> Path:
        """
        Return the given path, or the first free variation of it if it is taken: "a.pdf" -> "a (1).pdf".
        shutil.move overwrites existing files silently, so the destination must always be free.
        """
        # Folder names have no extension: "v1.2" must become "v1.2 (1)"
        stem, suffix = (path.name, "") if path.is_dir() else (path.stem, path.suffix)

        candidate = path
        counter = 1
        while self.exists(candidate):
            candidate = path.with_name(f"{stem} ({counter}){suffix}")
            counter += 1

        return candidate

    def has_files(self, folder_path: Path) -> bool:
        """
        Check if there is any file left in the folder, at any depth.
        If part of the folder cannot be read, assume there is.
        """
        def raise_error(error: OSError):
            raise error

        try:
            return any(self.exists(Path(root) / file)
                       for root, _, files in os.walk(folder_path, onerror=raise_error)
                       for file in files)
        except OSError as e:
            logger.error("Error reading folder %s: %s", folder_path, e)
            return True


class RealFileOperations(FileOperations):
    def exists(self, path: Path) -> bool:
        return os.path.lexists(path)

    def make_folder(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def move(self, source: Path, destination: Path) -> None:
        try:
            shutil.move(str(source), str(destination))
        except Exception:
            self.__discard_failed_copy(source, destination)
            raise

        self.moved_count += 1
        logger.info("Moved %s to %s", source, destination)

    def trash(self, path: Path, reason: str) -> None:
        send2trash(str(path))
        logger.info("Sent %s to the trash (%s)", path, reason)

    def delete(self, path: Path, reason: str) -> None:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            os.remove(path)
        logger.info("Deleted %s permanently (%s)", path, reason)

    @staticmethod
    def __discard_failed_copy(original: Path, copy: Path):
        """
        When a file is in use, shutil.move copies it but cannot remove the original.
        Discard that copy, only while the original is still there, or each run would add another one.
        """
        try:
            if original.is_file() and copy.is_file():
                copy.unlink()
        except OSError as e:
            logger.error("Error discarding incomplete copy %s: %s", copy, e)


class DryRunFileOperations(FileOperations):
    """
    Announce each operation without touching the disk.
    It remembers what would have changed, so later decisions (repeated names, empty folders) are the real ones.
    """

    def __init__(self):
        super().__init__()
        self.removed_count = 0

        self.__added: set[Path] = set()
        self.__gone: set[Path] = set()

    def exists(self, path: Path) -> bool:
        path = self.__normalize(path)
        if path in self.__added:
            return True
        if any(gone in self.__gone for gone in (path, *path.parents)):
            return False
        return os.path.lexists(path)

    def make_folder(self, path: Path) -> None:
        path = self.__normalize(path)
        for folder in (path, *path.parents):
            if self.exists(folder):
                break
            self.__added.add(folder)

    def move(self, source: Path, destination: Path) -> None:
        self.__remove(source)
        self.__added.add(self.__normalize(destination))
        self.moved_count += 1
        logger.info("[DRY RUN] Would move %s to %s", source, destination)

    def trash(self, path: Path, reason: str) -> None:
        self.__remove(path)
        self.removed_count += 1
        logger.info("[DRY RUN] Would send %s to the trash (%s)", path, reason)

    def delete(self, path: Path, reason: str) -> None:
        self.__remove(path)
        self.removed_count += 1
        logger.info("[DRY RUN] Would delete %s permanently (%s)", path, reason)

    def __remove(self, path: Path):
        path = self.__normalize(path)
        self.__added.discard(path)
        self.__gone.add(path)

    @staticmethod
    def __normalize(path: Path) -> Path:
        return Path(os.path.abspath(path))
