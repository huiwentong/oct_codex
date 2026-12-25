import hashlib
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
import unittest
import zipfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backend as api
import launcher as ui

KEY = "demo-key-test-only"


class Tests(unittest.TestCase):
    def setUp(self):
        # Keep every sync target, including user/machine settings, inside this test.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        shutil.copytree(ROOT / "Knowledge", self.base / "Knowledge")
        installer = self.base / "Knowledge/InstallMD.ps1"
        script = installer.read_text("utf-8-sig")
        start = script.index("$offline=Join-Path")
        end = script.index("    $paths=@", start)
        script = script[:start] + """if ($Target -eq 'All') {
    $homes=@($PrimaryHome,"$PSScriptRoot/personal","$PSScriptRoot/offline",
        "$PSScriptRoot/custom","$PSScriptRoot/CUSTOM/")
""" + script[end:]
        installer.write_text(script, "utf-8-sig")
        root = patch.object(api, "ROOT", self.base)
        root.start()
        self.addCleanup(root.stop)

    def test_installer_search_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "installer/Codex-Win64.zip"
            local.parent.mkdir()
            shared = root / "shared.zip"
            checksum = local.with_suffix(".zip.sha256")
            with patch.object(api, "ARCHIVE", local), patch.object(api, "SHARED_ARCHIVE", shared):
                def install_to(name):
                    return api.install(root / name, lambda *_: None)

                with self.assertRaisesRegex(api.LaunchError, "installer/Codex-Win64.zip.*shared.zip"):
                    install_to("missing")
                data = b"test runtime"
                digest = hashlib.sha256(data).hexdigest()
                with zipfile.ZipFile(local, "w") as package:
                    for name in api.REQUIRED:
                        package.writestr(name, data)
                    package.writestr("payload.sha256", "".join(
                        f"{digest}  {name}\n" for name in api.REQUIRED))
                checksum.write_text(hashlib.sha256(local.read_bytes()).hexdigest(), "ascii")
                shared.write_bytes(b"wrong package")
                self.assertEqual(install_to("first"), root / "first")
                local.replace(shared)
                self.assertEqual(install_to("second"), root / "second")
                local.write_bytes(b"corrupt")
                with self.assertRaisesRegex(api.LaunchError, "SHA-256"):
                    install_to("invalid")

    def test_prepare_syncs_before_model_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "主目录"
            home.mkdir()
            guide = home / "AGENTS.md"
            guide.touch()
            override = home / "AGENTS.override.md"
            override.write_text("个人规则", "utf8")
            app = {"root": tmp, "store": "store-app", "home": str(home)}
            run_ps = api.ps
            def dispatch(script, *args, **kwargs):
                if script.name == "Start-Codex.ps1":
                    return json.dumps(app)
                return run_ps(script, *args, **kwargs)
            with patch.object(api, "ps", side_effect=dispatch), patch.object(api, "lookup_key") as lookup:
                for _ in range(2):
                    api.prepare(lambda *_: None)
                lookup.assert_not_called()
            for path in (guide, override):
                self.assertEqual(path.read_text("utf8").count("<!-- OCT-CULTURE:BEGIN -->"), 1)
            self.assertTrue(override.read_text("utf8").startswith("个人规则"))
            self.assertTrue((home / "knowledge/OCT/Houdini.md").is_file())
            for folder in ("personal", "offline", "custom"):
                other = self.base / "Knowledge" / folder
                self.assertEqual((other / "AGENTS.md").read_bytes(), guide.read_bytes())
                for doc in (ROOT / "Knowledge/knowledge/OCT").glob("*.md"):
                    self.assertEqual((other / "knowledge/OCT" / doc.name).read_bytes(), doc.read_bytes())
                self.assertFalse((other / "oct.key").exists())

    def test_sync_rejects_missing_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(api, "ps"):
            with self.assertRaisesRegex(api.LaunchError, "AGENTS.md"):
                api.sync_knowledge(tmp)

    def test_api(self):
        with patch.object(api.requests.Session, 'get') as get:
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"data": [{"id":"a"}, {"id":"a"}, {"id":"x/y"}]}
            self.assertEqual(api.models(KEY), ["a","x/y"])
            get.assert_called_once_with("http://192.168.16.66/v1/models",
                headers={"Authorization":"Bearer "+KEY},timeout=10,allow_redirects=False)
            get.return_value.status_code = 403
            with self.assertRaisesRegex(api.LaunchError, "403"):
                api.models(KEY)

    @patch("oct.data.shotgun.fast_sg.FastSg")
    def test_shotgrid(self, fast):
        find = fast.return_value.client.find_one
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                "USERNAME":"artist", "OCT_CODEX_API_KEY":"stale"}):
            home = Path(tmp)
            config = home / "config.toml"
            cache = home / "oct.key"
            find.return_value = {"sg_api_key":" "+KEY+" "}
            self.assertEqual(api.lookup_key(home), KEY)
            find.assert_called_once_with("HumanUser", [["login","is","artist"]], ["sg_api_key"])
            other = '[model_providers.other]\nenv_key="OTHER"\n'
            for row in (None, {}, {"sg_api_key":None}, {"sg_api_key":"  "}):
                cache.write_bytes(b"old")
                config.write_text('model="demo"\n[model_providers.oct_tokenswitch]\n'
                                  'env_key="OLD"\nexperimental_bearer_token="old"\n'
                                  '[model_providers.oct_tokenswitch.auth]\nargs=["old"]\n'+other)
                find.return_value = row
                with self.assertRaisesRegex(api.LaunchError, api.MISSING):
                    api.authorized_models({"home":tmp})
                self.assertFalse(cache.exists())
                self.assertEqual(config.read_text(),'model="demo"\n[model_providers.oct_tokenswitch]\n'+other)
            find.side_effect = RuntimeError(KEY)
            with self.assertRaisesRegex(api.LaunchError, "ShotGrid") as caught:
                api.lookup_key(home)
            self.assertNotIn(KEY,str(caught.exception))

    def test_qt(self):
        application = ui.QApplication.instance() or ui.QApplication([])
        with patch.object(api, "prepare",return_value={"store":""}), \
             patch.object(api,"authorized_models",return_value=[api.DEFAULT, "x/y"]) as fetch, \
             patch.object(api,"launch") as launch:
            window = ui.Window()
            window.show()
            def wait():
                limit = time.monotonic() + 10
                while window.busy and time.monotonic() < limit:
                    application.processEvents()
                    time.sleep(.01)
                self.assertFalse(window.busy)
            wait()
            self.assertEqual(window.model.currentText(),api.DEFAULT)
            if os.environ.get("OCT_QT_PREVIEW"):
                application.processEvents()
                window.grab().save(os.environ["OCT_QT_PREVIEW"])
            self.assertFalse(hasattr(window,"key"))
            with patch.object(ui.QMessageBox, "warning") as warning:
                fetch.side_effect = api.LaunchError(api.MISSING)
                window.reload.click()
                wait()
                warning.assert_called_once_with(window,"ShotGrid",api.MISSING)
                fetch.side_effect = None
            self.assertFalse(window.go.isEnabled())
            window.reload.click()
            wait()
            window.model.setCurrentIndex(1)
            window.levels.button(2).click()
            window.go.click()
            wait()
            self.assertEqual(launch.call_args.args[1:3], ("x/y","high"))

    @patch.object(api,"lookup_key",return_value=KEY)
    @patch.object(api,"models",return_value=["Test/a","Test/b"])
    def test_local(self, models, lookup):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            app_root = ROOT.parents[1] / "CodexOffline/verify"
            if not (app_root / "app/resources/codex.exe").exists():
                self.skipTest("local Codex test runtime not present")
            with patch.dict(os.environ, {"OCT_CODEX_APP_ROOT":str(app_root),"LOCALAPPDATA":tmp}):
                found = json.loads(api.ps(api.SCRIPTS / "Start-Codex.ps1"))
                self.assertEqual(Path(found["root"]),app_root)
            # Replace the final GUI handoff in a test-only script copy.
            (d / "scripts").mkdir()
            shutil.copytree(ROOT / "Knowledge", d / "Knowledge")
            script=(api.SCRIPTS / "Gateway.ps1").read_text("utf-8-sig")
            script=script.replace("Start-Process -FilePath", "Test-Handoff -FilePath")
            self.assertNotIn("Start-Process",script)
            script=script.replace("$ErrorActionPreference='Stop'",
                "function Test-Handoff {param($FilePath,$ArgumentList,$WorkingDirectory);"
                "if($env:OCT_CODEX_API_KEY -ne 'demo-key-test-only') {throw 'wrong key'};"
                "if($env:OCT_FAIL){throw 'simulated failure'} }; $ErrorActionPreference='Stop'")
            (d / "scripts/Gateway.ps1").write_text(script,"utf-8-sig")
            home=d/"home"
            home.mkdir()
            config=home/"config.toml"
            config.write_text('[projects."D:/demo"]\ntrust_level="trusted"\n',"utf8")
            with patch.object(api,'SCRIPTS',d/'scripts'):
                for store in ("","fake-app-id"):
                    info={"root":str(app_root),"home":str(home),"store":store}
                    api.launch(info,"Test/a","high",lambda *_:None)
                    text=config.read_text("utf8")
                    self.assertIn('model = "Test/a"',text)
                    self.assertIn('model_reasoning_effort = "high"',text)
                    self.assertNotIn(KEY,text)
                    self.assertIn("D:/demo",text)
                    self.assertIn("十月文化",(home/"AGENTS.md").read_text("utf8"))
                    self.assertNotIn(KEY,(home/"oct.key").read_text())
                with patch.dict(os.environ,{"OCT_FAIL":"1"}):
                    with self.assertRaises(api.LaunchError):
                        api.launch(info,"Test/b","low",lambda *_:None)
                    self.assertEqual(text,config.read_text("utf8"))
                with patch.object(api, "sync_knowledge"):
                    (home / "AGENTS.md").write_text("unrelated", "utf8")
                    with self.assertRaisesRegex(api.LaunchError, "全局规则"):
                        api.launch(info,"Test/b","low",lambda *_:None)
                    self.assertEqual(text,config.read_text("utf8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
