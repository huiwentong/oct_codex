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
        archive = self.base / "installer/Codex-Win64.zip"
        archive.parent.mkdir()
        for item in (patch.object(api, "ROOT", self.base), patch.object(api, "ARCHIVE", archive),
                     patch.object(api, "SHARED_ARCHIVE", self.base / "shared.zip"),
                     patch.dict(os.environ, {"LOCALAPPDATA": str(self.base),
                                             "CODEX_HOME": str(self.base / "personal")})):
            item.start()
            self.addCleanup(item.stop)
        self.package(b"first")

    def package(self, data):
        digest = hashlib.sha256(data).hexdigest()
        with zipfile.ZipFile(api.ARCHIVE, "w") as package:
            for name in api.REQUIRED:
                package.writestr(name, data)
            package.writestr("payload.sha256", "".join(
                f"{digest}  {name}\n" for name in api.REQUIRED))
        api.ARCHIVE.with_suffix(".zip.sha256").write_text(
            hashlib.sha256(api.ARCHIVE.read_bytes()).hexdigest(), "ascii")

    def test_update_and_repair(self):
        def prepare():
            return api.prepare(lambda *_: None)
        with patch.object(api, "sync_knowledge"):
            app = prepare()
            root = Path(app["root"])
            exe = root / api.REQUIRED[0]
            api.ARCHIVE.rename(api.SHARED_ARCHIVE)
            with patch.object(api, "install") as install:
                prepare()
                install.assert_not_called()
            exe.write_bytes(b"bad")
            prepare()
            self.assertEqual(exe.read_bytes(), b"first")
            self.package(b"second")
            with patch.object(api, "lookup_key") as lookup, self.assertRaises(api.LaunchError):
                api.launch(app, "test", "low", lambda *_: None)
            lookup.assert_not_called()
            prepare()
            self.assertEqual(exe.read_bytes(), b"second")
            self.package(b"third")
            with patch.object(api, "current", return_value=False), self.assertRaises(api.LaunchError):
                prepare()
            self.assertEqual(exe.read_bytes(), b"second")
            api.ARCHIVE.write_bytes(b"broken")
            with self.assertRaisesRegex(api.LaunchError, "SHA-256"):
                prepare()
            self.assertEqual(exe.read_bytes(), b"second")
            api.ARCHIVE.with_suffix(".zip.sha256").unlink()
            with self.assertRaisesRegex(api.LaunchError, "校验文件"):
                prepare()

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

                checksum.write_text("0" * 64, "ascii")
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
            home = self.base / "OCT-Codex/home"
            home.mkdir(parents=True)
            guide = home / "AGENTS.md"
            guide.touch()
            override = home / "AGENTS.override.md"
            override.write_text("个人规则", "utf8")
            with patch.object(api, "lookup_key") as lookup:
                for _ in range(2):
                    api.prepare(lambda *_: None)
                lookup.assert_not_called()
            for path in (guide, override):
                self.assertEqual(path.read_text("utf8").count("<!-- OCT-CULTURE:BEGIN -->"), 1)
            self.assertTrue(override.read_text("utf8").startswith("个人规则"))
            self.assertTrue((home / "knowledge/OCT/Houdini.md").is_file())
            self.assertFalse((self.base / "personal").exists())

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

    def test_personal_button(self):
        application = ui.QApplication.instance() or ui.QApplication([])
        with patch.object(api, "prepare", return_value={"personal": True}), \
             patch.object(api, "authorized_models") as fetch, \
             patch.object(api, "launch_personal") as personal:
            window = ui.Window()
            def wait():
                limit = time.monotonic() + 10
                while window.busy and time.monotonic() < limit:
                    application.processEvents()
                    time.sleep(.01)
                self.assertFalse(window.busy)
            wait()
            fetch.assert_not_called()
            self.assertTrue(window.personal.isEnabled())
            window.personal.click()
            wait()
            personal.assert_called_once()

    def test_qt(self):
        application = ui.QApplication.instance() or ui.QApplication([])
        with patch.object(api, "prepare",return_value={"installed":True}), \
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
            self.assertTrue(window.personal.isEnabled())
            with patch.object(ui.QMessageBox, "question", return_value=ui.QMessageBox.No), \
                 patch.object(api, "launch_personal") as personal:
                window.personal.click()
                personal.assert_not_called()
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
            app_root = api.install(d / "Program", lambda *_: None)
            # Replace the final GUI handoff in a test-only script copy.
            (d / "scripts").mkdir()
            shutil.copytree(ROOT / "Knowledge", d / "Knowledge")
            script=(api.SCRIPTS / "Gateway.ps1").read_text("utf-8-sig")
            script=script.replace("Start-Process -FilePath", "Test-Handoff -FilePath")
            self.assertNotIn("Start-Process",script)
            script=script.replace("Get-Process -Name ChatGPT,Codex -ErrorAction SilentlyContinue", "@()")
            script=script.replace("& $cli features list 2>&1 | Out-Null", "$LASTEXITCODE=0")
            script=script.replace("& $cli debug prompt-input 'Check instructions' 2>$null | Out-String",
                "[pscustomobject]@{content=@(@{type='input_text';text=[IO.File]::ReadAllText("
                "(Join-Path $dir 'AGENTS.md'))})} | ConvertTo-Json -Depth 5")
            self.assertNotIn("& $cli", script)
            script=script.replace("$ErrorActionPreference='Stop'",
                "function Test-Handoff {param($FilePath,$ArgumentList,$WorkingDirectory);"
                "if($Action -eq 'Personal') {if($env:OCT_CODEX_API_KEY -or $env:OPENAI_BASE_URL "
                "-or $env:OPENAI_API_KEY -or $env:CODEX_API_KEY){throw 'leaked key'}}"
                "elseif($env:OCT_CODEX_API_KEY -ne 'demo-key-test-only') {throw 'wrong key'};"
                "if($env:OCT_FAIL){throw 'simulated failure'} }; $ErrorActionPreference='Stop'")
            (d / "scripts/Gateway.ps1").write_text(script,"utf-8-sig")
            home=d/"home"
            home.mkdir(parents=True)
            config=home/"config.toml"
            config.write_text('check_for_update_on_startup = true\n[projects."D:/demo"]\ntrust_level="trusted"\n',"utf8")
            with patch.object(api,'SCRIPTS',d/'scripts'):
                for _ in range(2):
                    info={"root":str(app_root),"home":str(home)}
                    api.launch(info,"Test/a","high",lambda *_:None)
                    text=config.read_text("utf8")
                    self.assertIn('model = "Test/a"',text)
                    self.assertIn('model_reasoning_effort = "high"',text)
                    self.assertNotIn(KEY,text)
                    self.assertIn("D:/demo",text)
                    self.assertEqual(text.count("check_for_update_on_startup"), 1)
                    self.assertIn("check_for_update_on_startup = false", text)
                    self.assertIn("十月文化",(home/"AGENTS.md").read_text("utf8"))
                    self.assertNotIn(KEY,(home/"oct.key").read_text())
                with patch.dict(os.environ,{"OCT_FAIL":"1"}):
                    with self.assertRaises(api.LaunchError):
                        api.launch(info,"Test/b","low",lambda *_:None)
                    self.assertEqual(text,config.read_text("utf8"))
                guide = (home / "AGENTS.md").read_bytes()
                auth = home / "auth.json"
                auth.write_text("personal-session", "utf8")
                marker = home / "oct-personal.mode"
                with patch.dict(os.environ, {"OCT_FAIL":"1"}), self.assertRaises(api.LaunchError):
                    api.launch_personal(info,lambda *_:None)
                self.assertFalse(marker.exists())
                self.assertEqual(text,config.read_text("utf8"))
                self.assertTrue((home / "oct.key").exists())
                other = '[model_providers.other]\nbase_url="https://example.org"\n'
                config.write_text(text+'\n[model_providers.oct_tokenswitch.auth]\nargs=["old"]\n'+other,"utf8")
                with patch.object(api, "lookup_key") as fetch, patch.dict(os.environ, {
                        "OPENAI_BASE_URL":"demo","OPENAI_API_KEY":"demo","CODEX_API_KEY":"demo"}):
                    api.launch_personal(info,lambda *_:None)
                    fetch.assert_not_called()
                cleaned=config.read_text("utf8")
                for value in ("oct_tokenswitch", "192.168.16.66", "model_catalog_json", "Test/a", "OCT_CODEX_API_KEY"):
                    self.assertNotIn(value,cleaned)
                self.assertIn(other,cleaned)
                self.assertIn("D:/demo",cleaned)
                self.assertTrue(marker.is_file())
                self.assertFalse((home / "oct.key").exists())
                self.assertEqual(guide,(home / "AGENTS.md").read_bytes())
                self.assertEqual(auth.read_text("utf8"),"personal-session")
                api.launch(info,"Test/a","high",lambda *_:None)
                self.assertFalse(marker.exists())
                text=config.read_text("utf8")
                self.assertIn("oct_tokenswitch",text)
                with patch.object(api, "sync_knowledge"):
                    (home / "AGENTS.md").write_text("unrelated", "utf8")
                    with self.assertRaisesRegex(api.LaunchError, "全局规则"):
                        api.launch(info,"Test/b","low",lambda *_:None)
                    self.assertEqual(text,config.read_text("utf8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
