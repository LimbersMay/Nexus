from services.file_operations import FileOperations
from services.path_repository import PathRepository
from services.settings_repository import SettingsRepository


class DirectoryCreator:
    def __init__(self, path_repository: PathRepository, settings_repository: SettingsRepository,
                 file_operations: FileOperations):
        self.__path_repository = path_repository
        self.__settings_repository = settings_repository
        self.__file_operations = file_operations

    def execute(self) -> None:
        destination_path = self.__path_repository.get_destination_path()
        sorting_rules = self.__settings_repository.get_sorting_rules()

        for rule in sorting_rules:
            if rule.destination_folder:
                self.__file_operations.make_folder(destination_path / rule.destination_folder)
