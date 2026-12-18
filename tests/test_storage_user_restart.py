"""Regression fixtures for the host's UIAutomator XML selectors."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

spec=importlib.util.spec_from_file_location("restart",Path(__file__).resolve().parents[1]/"scripts/check-storage-user-restart.py")
m=importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {"ANDROID_HOME":"/synthetic-sdk","ANDROID_SERIAL":"emulator-5556"}):
    spec.loader.exec_module(m)

def node(text, package=m.TARGET, enabled="true"):
    return ET.Element("node", text=text, package=package, enabled=enabled, bounds="[0,0][100,50]")

class RestartSelectors(unittest.TestCase):
    def test_leaf_button_observed(self):
        leaf=node("Ouvrir les paramètres Android")
        self.assertEqual(len(leaf),0)
        with patch.object(m,"nodes",return_value=[leaf]), patch.object(m.time,"sleep") as sleep:
            found=m.wait_for(lambda es:m.labeled(es,"Ouvrir les paramètres Android",m.TARGET))
            self.assertIs(found,leaf)
            sleep.assert_not_called()
    def test_settings_leaf_observed(self):
        leaf=node("Force stop","com.android.settings")
        with patch.object(m,"nodes",return_value=[leaf]):
            self.assertIs(m.wait_for(lambda es:m.labeled(es,"Force stop","com.android.settings")),leaf)
    def test_foreign_or_disabled_button_not_selected(self):
        self.assertIsNone(m.labeled([node("Ouvrir les paramètres Android","other.app"),node("Ouvrir les paramètres Android",enabled="false")],"Ouvrir les paramètres Android",m.TARGET))
    def test_pending_takes_precedence_over_ready(self):
        self.assertEqual(m.startup_state([node("Bienvenue dans ASTRA"),node("Ouvrir les paramètres Android")]),"pending")
    def test_ready_is_scoped(self):
        self.assertIsNone(m.startup_state([node("Bienvenue dans ASTRA","other.app")]))
        self.assertEqual(m.startup_state([node("Bienvenue dans ASTRA")]),"ready")

if __name__=="__main__": unittest.main()
