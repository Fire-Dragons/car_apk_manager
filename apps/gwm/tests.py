# -*- coding: utf-8 -*-
from django.test import TestCase
from django.urls import reverse
from .models import Apk
from .mango import (
    DEFAULT_MANGO_DESC,
    DEFAULT_MANGO_VER,
    classify_mango_request,
    mango_response_body,
    size_kb_from_human,
)


class MangoProtocolTests(TestCase):
    def setUp(self):
        self.apk = Apk.objects.create(
            name="mgtv_auto.apk",
            version="7.3.501",
            describe="芒果TV车机版",
            file_url="http://127.0.0.1:80/dl/mgtv_auto.apk",
            file_md5="28f13317fe7cd182560454d274c3a835",
            file_size="10.5MB",
            comment="优化播放体验",
            locked=True,
            status="public",
        )

    def test_size_kb_from_human(self):
        self.assertEqual(size_kb_from_human("10.5MB"), 10752)
        self.assertEqual(size_kb_from_human("900.0KB"), 900)
        self.assertEqual(size_kb_from_human("1GB"), 1048576)
        self.assertEqual(size_kb_from_human("512B"), 0)
        self.assertEqual(size_kb_from_human("unknown"), 0)
        self.assertEqual(size_kb_from_human(None), 0)

    def test_classify_mango_request(self):
        self.assertEqual(classify_mango_request("/mgtv/appUpdate"), "app_update")
        self.assertEqual(classify_mango_request("/mgtv/appupdate?a=1"), "app_update")
        self.assertEqual(classify_mango_request("/appUpdate/"), "app_update")
        self.assertEqual(classify_mango_request("/mgtv/pluginUpdate"), "plugin_update")
        self.assertEqual(classify_mango_request("/mgtv/patchUpdate"), "patch_update")
        self.assertIsNone(classify_mango_request("/mgtv/other"))

    def test_app_update_body(self):
        body = mango_response_body("app_update", self.apk, now_ms=1766667000000)
        self.assertEqual(body["errno"], "0")
        self.assertEqual(body["serverTime"], 1766667000000)
        self.assertEqual(len(body["seqid"]), 16)
        data = body["data"]
        self.assertEqual(data["state"], "0")
        self.assertEqual(data["url"], self.apk.file_url)
        self.assertEqual(data["apkmd5"], self.apk.file_md5)
        self.assertEqual(data["sizeKb"], "10752")
        self.assertEqual(data["ver"], DEFAULT_MANGO_VER)
        self.assertEqual(data["desc"], "升级内容描述:芒果TV车机版;优化播放体验")
        self.assertEqual(data["update_time"], "2025-12-25 12:50:00")
        self.assertEqual(data["upgrade_passage"], "")
        self.assertEqual(data["up_silent"], "")

    def test_plugin_and_patch_update_body(self):
        plugin = mango_response_body("plugin_update", self.apk, now_ms=1766667000000)
        self.assertEqual(plugin["code"], 0)
        self.assertEqual(plugin["data"]["version"], "9.9.9")
        self.assertEqual(plugin["data"]["url"], self.apk.file_url)
        self.assertEqual(plugin["data"]["md5"], self.apk.file_md5)
        self.assertEqual(plugin["data"]["sizeKb"], "10752")

        patch = mango_response_body("patch_update", self.apk, now_ms=1766667000000)
        self.assertEqual(patch["errno"], "0")
        self.assertEqual(patch["data"], {"patch": {}, "state": "1"})

    def test_no_locked_apk_returns_no_update(self):
        body = mango_response_body("app_update", None, now_ms=1766667000000)
        self.assertEqual(body["data"], {"patch": {}, "state": "1"})

    def test_json_escaping(self):
        self.apk.describe = '版本 "v7" \\ 测试'
        self.apk.save()
        body = mango_response_body("app_update", self.apk, now_ms=1766667000000)
        self.assertEqual(body["data"]["desc"], '升级内容描述:版本 "v7" \\ 测试;优化播放体验')

    def test_default_desc_when_empty(self):
        self.apk.describe = ""
        self.apk.comment = ""
        self.apk.save()
        body = mango_response_body("app_update", self.apk, now_ms=1766667000000)
        self.assertEqual(body["data"]["desc"], DEFAULT_MANGO_DESC)

    def test_views(self):
        for path, expected in [
            ("/mgtv/appUpdate", "app_update"),
            ("/mgtv/appupdate", "app_update"),
            ("/mgtv/pluginUpdate", "plugin_update"),
            ("/mgtv/patchUpdate", "patch_update"),
        ]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            if expected == "app_update":
                self.assertEqual(data["data"]["url"], self.apk.file_url)
            elif expected == "plugin_update":
                self.assertEqual(data["code"], 0)
            else:
                self.assertEqual(data["data"], {"patch": {}, "state": "1"})

        gwm_resp = self.client.get(reverse("gwm_h6_apk_update"))
        self.assertEqual(gwm_resp.status_code, 200)
        self.assertEqual(gwm_resp.json()["code"], 200)
