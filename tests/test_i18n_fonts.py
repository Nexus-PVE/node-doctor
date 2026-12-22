"""Settings tabs, fonts and the Vietnamese page language (0.8.0)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import server, settings

STATIC = Path(server.__file__).parent / "static"


class SettingsTest(unittest.TestCase):
    def test_font_and_language_choices(self):
        self.assertEqual(settings.FIELDS["FONT"]("jetbrains"), "jetbrains")
        self.assertEqual(settings.FIELDS["UI_LANGUAGE"]("vi"), "vi")
        for field, bad in (("FONT", "comic-sans"), ("UI_LANGUAGE", "fr")):
            with self.assertRaises(ValueError):
                settings.FIELDS[field](bad)

    def test_config_defaults_and_values(self):
        cfg = server.load_config({"FONT": "plex", "UI_LANGUAGE": "vi"}, resolve=False)
        self.assertEqual((cfg["font"], cfg["lang"]), ("plex", "vi"))
        # LANGUAGE is the system's gettext variable (e.g. "en_US:en"): it must not be read.
        cfg = server.load_config({"FONT": "bogus", "LANGUAGE": "vi"}, resolve=False)
        self.assertEqual((cfg["font"], cfg["lang"]), ("hermes", "en"))

    def test_public_view(self):
        v = settings.public_view({}, {"font": "cascadia", "lang": "vi"})
        self.assertEqual((v["FONT"], v["UI_LANGUAGE"]), ("cascadia", "vi"))


class FontFilesTest(unittest.TestCase):
    def test_every_font_in_css_exists_with_licence(self):
        css = (STATIC / "style.css").read_text()
        files = re.findall(r'url\("fonts/([^"]+)"\)', css)
        self.assertEqual(len(files), 16)
        for f in files:
            self.assertTrue((STATIC / "fonts" / f).is_file(), f)
        for slug in ("jetbrains-mono", "cascadia-code", "ibm-plex-mono", "source-code-pro"):
            self.assertIn("SIL Open Font License", (STATIC / "fonts" / f"{slug}-LICENSE.txt").read_text())

    def test_font_options_match_settings(self):
        html = (STATIC / "index.html").read_text()
        sel = html.split('id="f-FONT"')[1].split("</select>")[0]
        self.assertEqual(tuple(re.findall(r'value="([^"]+)"', sel)), settings.FONTS)
        css = (STATIC / "style.css").read_text()
        for f in settings.FONTS[1:]:
            self.assertIn(f':root[data-font="{f}"]', css)


class TabsTest(unittest.TestCase):
    def test_every_setting_is_in_a_tab(self):
        html = (STATIC / "index.html").read_text()
        form = html.split('id="settings-form"')[1].split("</form>")[0]
        panels = re.split(r'<div class="tabpanel"', form)[1:]
        self.assertEqual(len(panels), 5)
        inside = set(re.findall(r'name="([A-Z_]+)"', "".join(panels)))
        self.assertEqual(inside, set(re.findall(r'name="([A-Z_]+)"', form)))
        self.assertTrue(set(settings.FIELDS) - {"ALERT_WEBHOOK_URL"} <= inside | {"ALERT_WEBHOOK_URL"})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class VietnameseTest(unittest.TestCase):
    """Runs i18n.js in node: every listed English text must translate, and a translated text
    must never itself be a key (the page re-translates what it changes)."""

    def run_js(self, body: str):
        js = ("global.localStorage={getItem:()=>null,setItem:()=>{}};global.Node={};global.document={};"
              + (STATIC / "i18n.js").read_text().replace("const I18N", "global.I18N") + "\n" + body)
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True)
        return json.loads(out.stdout)

    def test_no_translation_loops(self):
        bad = self.run_js("const v=Object.values(I18N.VI);"
                          "console.log(JSON.stringify(v.filter(x=>I18N.translate(x)!==null)))")
        self.assertEqual(bad, [])

    def test_samples(self):
        got = self.run_js("console.log(JSON.stringify(['Settings','1 ledger behind','all 10 checks OK · uptime 98.9% of 24 h',"
                          "'my-node-name','  Save  '].map(s=>I18N.translate(s))))")
        self.assertEqual(got, ["Cài đặt", "chậm 1 ledger", "10/10 mục kiểm tra OK · uptime 98.9% trong 24 giờ",
                               None, "  Lưu  "])

    def test_composed_texts(self):
        cases = {
            "failing 4 min · warnings 13.7 h": "lỗi 4 phút · cảnh báo 13.7 giờ",
            "uptime 99.9% · 0 incidents · warnings 13.7 h (Đồng bộ) · monitored 24.0 h":
                "uptime 99.9% · 0 sự cố · cảnh báo 13.7 giờ (Đồng bộ) · giám sát 24.0 giờ",
            "105 kB/s in · 102 kB/s out": "105 kB/s vào · 102 kB/s ra",
            "up 14d 9h": "uptime 14d 9h",
            "Score 55. Needs attention: Sync, Peer port.": "Điểm 55. Cần xem: Đồng bộ, Cổng peer.",
            "uptime 100% · 0 incidents · no warnings · 14.8 h marked as false alarm · monitored 45.7 h":
                "uptime 100% · 0 sự cố · không cảnh báo · 14.8 giờ đánh dấu báo động giả · giám sát 45.7 giờ",
            # 0.9.1 - 0.9.3
            "load (4 cores)": "tải (4 core)",
            "Memory use is rising about 1.2 points a day.": "Mức dùng RAM đang tăng khoảng 1.2 điểm phần trăm mỗi ngày.",
            "container CPU: now 18%, average 26%, peak 37%": "CPU của container: hiện tại 18%, trung bình 26%, cao nhất 37%",
            "Dec 18, 12:33 PM · quorum set: 3 → 4 validators (stops if 3 fail)":
                "Dec 18, 12:33 PM · quorum set: 3 → 4 validator (dừng nếu 3 validator lỗi)",
            "Dec 19, 10:22 PM · wider quorum: 7 → 8 nodes": "Dec 19, 10:22 PM · quorum mở rộng: 7 → 8 node",
            "32% used on /data, 366 GB free. Early estimate from 14 h of readings: /data grows about 14 GB a day, full in about 26 days.":
                "Đã dùng 32% trên /data, còn 366 GB. Ước tính sớm từ 14 giờ số liệu: /data tăng khoảng 14 GB mỗi ngày, sẽ đầy sau khoảng 26 ngày.",
        }
        got = self.run_js("console.log(JSON.stringify(%s.map(s=>I18N.translate(s))))" % json.dumps(list(cases)))
        self.assertEqual(got, list(cases.values()))

    def test_doctor_and_check_texts_have_vietnamese(self):
        """Every sentence the doctor's rules and the alerts' check names can show is translated."""
        from nodedoctor import doctor
        texts = {s for by in doctor.RULES.values() for steps in by.values() for s in steps}
        texts |= set(doctor.UNREACHABLE_STEPS) | set(doctor.STALL_STEPS)
        for level in ({"checks": [], "score": 100},
                      {"checks": [{"id": "sync", "label": "Sync", "status": "fail"}], "score": 40},
                      {"unreachable": True, "node": "192.168.1.20"},
                      {"checks": [], "score": 90, "info": {"network_stall_s": 300}}):
            texts.add(doctor.rule_diagnosis(level)["summary"])
        got = self.run_js("console.log(JSON.stringify(%s.filter(s=>I18N.translate(s)===null)))" % json.dumps(sorted(texts)))
        self.assertEqual(got, [])

    def test_english_page_never_shows_vietnamese(self):
        # t() is what app.js uses for text it builds itself (e.g. "Saved." after Save).
        got = self.run_js("console.log(JSON.stringify([I18N.lang, I18N.t('Saved.'), I18N.t('Agent token ends in …ab12.')]))")
        self.assertEqual(got, ["en", "Saved.", "Agent token ends in …ab12."])
        app = (STATIC / "app.js").read_text()
        self.assertNotIn("I18N.translate(", app)


if __name__ == "__main__":
    unittest.main()
