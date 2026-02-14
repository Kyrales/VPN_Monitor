from services.process_matcher import matches

def test_matches_exact():
    assert matches("chrome", "chrome.exe")
    assert matches("chrome", "CHROME.EXE")

def test_matches_substring():
    assert matches("win", "winword.exe")
    assert not matches("word", "excel.exe")

def test_matches_regex():
    assert matches("re:^chrome", "chrome.exe")
    assert not matches("re:^chrome", "google-chrome.exe")
    assert matches("re:.*\\.exe$", "app.exe")

def test_matches_invalid_regex():
    # Should safely return False
    assert not matches("re:[", "app.exe")

def test_matches_case_insensitive_regex():
    assert matches("re:^test", "TEST.exe")
