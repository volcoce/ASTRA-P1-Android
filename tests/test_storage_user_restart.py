"""Regression fixtures for the host's UIAutomator XML selectors."""
import importlib.util
import os
import subprocess
import tempfile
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

    def test_logcat_selector_rejects_unrelated_or_secret_lines(self):
        sample = "\n".join([
            "12-18 00:01 I ActivityManager: Start proc org.astra.publicapp.preview.storagetest for instrumentation",
            "12-18 00:02 I ActivityManager: Start proc com.other.app for service",
            "12-18 00:03 I AndroidRuntime: FATAL EXCEPTION org.astra.publicapp.preview.storagetest",
            "12-18 00:04 I ActivityManager: bearer token=example org.astra.publicapp.preview.storagetest",
        ])
        selected = m.selected_logcat(sample)
        self.assertIn("Start proc org.astra.publicapp.preview.storagetest", selected)
        self.assertIn("FATAL EXCEPTION", selected)
        self.assertNotIn("com.other.app", selected)
        self.assertNotIn("bearer token", selected)

    def test_verification_handoff_requires_observed_pid(self):
        with patch.object(m,"pid",return_value="987"), patch.object(m,"adb") as adb:
            with self.assertRaises(RuntimeError): m.stop_isolated("123")
            adb.assert_not_called()
    def test_stop_waits_for_absence(self):
        with patch.object(m,"pid",side_effect=["123","123","",""]), patch.object(m,"adb") as adb, patch.object(m.time,"sleep"):
            m.stop_isolated("123")
            adb.assert_called_once_with("shell","am","force-stop",m.TARGET)
    def test_verification_stops_before_instrumentation(self):
        events=[]
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(m,"OUT",Path(directory)), patch.object(m,"stop_isolated",side_effect=lambda pid:events.append(("stop",pid))), patch.object(m,"adb",side_effect=lambda *a,**kw:events.append(("instrument",a)) or "report"), patch.object(m.subprocess,"run",side_effect=lambda *a,**kw:events.append(("validate",a))):
                m.verify_durable_ready("123")
            self.assertEqual([x[0] for x in events],["stop","instrument","validate"])
            self.assertIn("stopped=true",(Path(directory)/"user-restart.lifecycle.txt").read_text())
    def test_timeout_preserves_failure_report(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(m,"OUT",Path(directory)), patch.object(m,"stop_isolated"), patch.object(m,"adb",side_effect=subprocess.TimeoutExpired("instrument",90,output=b"partial")):
                with self.assertRaises(subprocess.TimeoutExpired): m.verify_durable_ready("123")
            self.assertIn("HOST_TIMEOUT",(Path(directory)/"user-restart.confirmed.txt").read_text())

if __name__=="__main__": unittest.main()
