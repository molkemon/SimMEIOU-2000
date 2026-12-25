import pytest

from launcher import eu4
from launcher.tests.fakes import FakeHost

HKCU, HKLM = 'HKEY_CURRENT_USER', 'HKEY_LOCAL_MACHINE'
STEAM_KEY = {(HKCU, r'Software\Valve\Steam', 'SteamPath'): 'c:/program files (x86)/steam'}
GAME = 'Europa Universalis IV'


def vdf(*paths):
    return '"libraryfolders"\n{\n' + ''.join(f'\t"{n}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t\t"label"\t\t""\n\t\t"apps"\n\t\t{{\n\t\t\t"236850"\t\t"5812345678"\n\t\t}}\n\t}}\n'
                                                for n, p in enumerate(paths)) + '}\n'


def test_library_on_another_drive_with_spaces_and_umlauts():
    h = FakeHost(registry=STEAM_KEY)
    h.add(r'C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf', vdf(r'C:\\Program Files (x86)\\Steam', r'E:\\Spiele für alle\\Steam Library'))
    want = rf'E:\Spiele für alle\Steam Library\steamapps\common\{GAME}'
    h.game(want)
    assert eu4.find(h) == want


def test_old_library_list_and_renamed_folder():
    h = FakeHost(registry=STEAM_KEY)
    h.add(r'C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf', '"LibraryFolders"\n{\n\t"TimeNextStatsReport"\t"1600000000"\n\t"1"\t\t"D:\\\\Games"\n}\n')
    h.add(r'D:\Games\steamapps\appmanifest_236850.acf', '"AppState"\n{\n\t"appid"\t"236850"\n\t"installdir"\t"EU4 beta"\n}\n')
    h.game(r'D:\Games\steamapps\common\EU4 beta')
    assert eu4.find(h) == r'D:\Games\steamapps\common\EU4 beta'


def test_incomplete_copy_is_skipped_for_a_complete_one():
    h = FakeHost(registry=STEAM_KEY)
    h.add(r'C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf', vdf(r'D:\\A', r'F:\\B', r'Z:\\gone'))
    h.game(rf'D:\A\steamapps\common\{GAME}', without=('map/',))
    h.game(rf'F:\B\steamapps\common\{GAME}')
    assert eu4.find(h) == rf'F:\B\steamapps\common\{GAME}'


def test_without_registry_the_usual_folders_are_tried():
    h = FakeHost()
    h.game(rf'G:\SteamLibrary\steamapps\common\{GAME}')
    assert eu4.find(h) == rf'G:\SteamLibrary\steamapps\common\{GAME}'


@pytest.mark.parametrize('folder', [rf'D:\GOG Games\{GAME}', rf'C:\XboxGames\{GAME}\Content'])
def test_other_shops(folder):
    h = FakeHost()
    h.game(folder)
    assert eu4.find(h) == folder


def test_epic_manifest():
    h = FakeHost()
    h.add(r'C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests\0.item', 'not json')
    h.add(r'C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests\1.item', '{"DisplayName": "Europa Universalis IV", "InstallLocation": "D:\\\\Epic\\\\eu4x"}')
    h.game(r'D:\Epic\eu4x')
    assert eu4.find(h) == r'D:\Epic\eu4x'


def test_remembered_folder_first_and_moved_game_found_again():
    h = FakeHost(registry=STEAM_KEY)
    h.game(r'D:\my\eu4')
    h.game(rf'C:\Program Files (x86)\Steam\steamapps\common\{GAME}')
    assert eu4.find(h, r'D:\my\eu4') == r'D:\my\eu4'
    assert eu4.find(h, r'D:\was\here') == rf'c:\program files (x86)\steam\steamapps\common\{GAME}'       # as the registry spells it


@pytest.mark.parametrize('steam', ['.steam/steam', '.local/share/Steam', '.var/app/com.valvesoftware.Steam/.local/share/Steam', 'snap/steam/common/.local/share/Steam'])
def test_linux(steam):
    h = FakeHost(windows=False)
    h.game(f'/home/jürgen/{steam}/steamapps/common/{GAME}')
    assert eu4.find(h) == f'/home/jürgen/{steam}/steamapps/common/{GAME}'


def test_linux_library_on_a_mounted_disk():
    h = FakeHost(windows=False)
    h.add('/home/jürgen/.local/share/Steam/steamapps/libraryfolders.vdf', vdf('/home/jürgen/.local/share/Steam', '/mnt/big disk/Steam "lib"'.replace('"', '\\"')))
    h.game(f'/mnt/big disk/Steam "lib"/steamapps/common/{GAME}')
    assert eu4.find(h) == f'/mnt/big disk/Steam "lib"/steamapps/common/{GAME}'


def test_nothing_there():
    assert eu4.find(FakeHost()) is None
    assert eu4.find(FakeHost(windows=False)) is None


@pytest.mark.parametrize('picked', [r'D:\S\steamapps\common\Europa Universalis IV\eu4.exe', r'"D:\S\steamapps\common\Europa Universalis IV"', r'D:\S',
                                    r'D:\S\steamapps\common', r'D:/S/steamapps', r'D:\S\steamapps\common\Europa Universalis IV\map',
                                    r'D:\S\steamapps\common\Europa Universalis IV\history\provinces'])
def test_a_pick_near_the_game_is_enough(picked):
    h = FakeHost()
    h.game(rf'D:\S\steamapps\common\{GAME}')
    assert eu4.settle(h, picked) == (rf'D:\S\steamapps\common\{GAME}', '')


def test_wrong_picks_say_what_is_wrong():
    h = FakeHost()
    h.add(r'D:\docs\letter.txt')
    h.add(r'D:\Mod\MEIOUandTaxes1\src\common\a.txt')
    h.add(r'D:\EU5\game\in_game\a.txt')
    h.game(r'D:\Half', without=('map/', 'history/provinces'))
    for p, part in ((r'D:\docs', 'none of the game'), (r'D:\docs\letter.txt', 'none of the game'), (r'D:\Mod', 'mod folder'), (r'D:\EU5', 'another game'),
                    (r'D:\nowhere', 'does not exist'), ('', 'Please choose'), ('relative', 'Please choose')):
        found, why = eu4.settle(h, p)
        assert found is None and part in why, p
    why = eu4.settle(h, r'D:\Half')[1]
    assert 'Missing: map/default.map, map/provinces.bmp, history/provinces/.' in why
