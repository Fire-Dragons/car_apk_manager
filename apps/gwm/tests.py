# -*- coding: utf-8 -*-
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse
from . import hitlog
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
        tmp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_dir, True)
        patcher = mock.patch.object(hitlog, "HIT_LOG", os.path.join(tmp_dir, "hits.jsonl"))
        patcher.start()
        self.addCleanup(patcher.stop)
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

    def test_non_update_mango_path_returns_hotbridge_fallback(self):
        fallback = mango_response_body(None, None, now_ms=1766667000000)
        self.assertEqual(fallback["errno"], "0")
        self.assertEqual(fallback["msg"], "成功")
        self.assertEqual(fallback["serverTime"], 1766667000000)
        self.assertEqual(fallback["data"], {})

        program = mango_response_body("program", None, now_ms=1766667000000)
        self.assertEqual(program["data"], {"program": {}, "plugins": []})

        resp = self.client.get("/v1/inott/start/getConfig")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["data"], {})

    def test_post_endpoints_bypass_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        for path in ("/mgtv/appUpdate", "/mgtv/appupdate", "/mgtv/AppUpdate", "/appUpdate"):
            resp = csrf_client.post(path, data="{}", content_type="application/json")
            self.assertEqual(resp.status_code, 200, path)
            self.assertEqual(resp.json()["data"]["url"], self.apk.file_url)
        resp = csrf_client.post(reverse("gwm_h6_apk_update"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["code"], 200)


class HijackVisibilityTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.hit_log = os.path.join(self.tmp, "hits.jsonl")
        self.dns_log = os.path.join(self.tmp, "dnsmasq.log")
        self.nginx_log = os.path.join(self.tmp, "hijack.log")
        self.patches = [
            mock.patch.object(hitlog, "HIT_LOG", self.hit_log),
            mock.patch.object(hitlog, "DNS_LOG", self.dns_log),
            mock.patch.object(hitlog, "NGINX_HIJACK_LOG", self.nginx_log),
        ]
        for p in self.patches:
            p.start()
        self.apk = Apk.objects.create(
            name="mgtv_auto.apk",
            version="7.3.501",
            file_url="http://127.0.0.1:80/dl/mgtv_auto.apk",
            locked=True,
            status="public",
        )

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_read_dns_and_nginx_logs(self):
        with open(self.dns_log, "w", encoding="utf-8") as f:
            f.write("Dec 26 14:00:00 dnsmasq[12]: query[A] dzsms.gwm.com.cn from 192.168.2.5\n")
            f.write("Dec 26 14:00:00 dnsmasq[12]: query[A] baidu.com from 192.168.2.5\n")
            f.write("Dec 26 14:00:01 dnsmasq[12]: query[A] ottupdate.api.mgtv.com from 192.168.2.5\n")
        with open(self.nginx_log, "w", encoding="utf-8") as f:
            f.write("2026-12-26T14:00:02+08:00|192.168.2.5|ottupdate.api.mgtv.com|"
                    "GET /mgtv/appUpdate HTTP/1.1|200|123|MangoTV\n")
            f.write("2026-12-26T14:00:03+08:00|192.168.2.5|other.example.com|"
                    "GET / HTTP/1.1|200|10|curl\n")
        dns = hitlog.read_dns_hits()
        self.assertEqual(len(dns), 2)
        self.assertEqual(dns[0]["domain"], "ottupdate.api.mgtv.com")
        self.assertEqual(dns[0]["remote_addr"], "192.168.2.5")
        self.assertEqual(dns[1]["domain"], "dzsms.gwm.com.cn")
        nginx = hitlog.read_nginx_hits()
        self.assertEqual(len(nginx), 1)
        self.assertEqual(nginx[0]["host"], "ottupdate.api.mgtv.com")
        self.assertEqual(nginx[0]["status"], "200")

    def test_status_state_progression(self):
        self.assertEqual(hitlog.collect_status()["state"], "waiting")
        with open(self.dns_log, "w", encoding="utf-8") as f:
            f.write("Dec 26 14:00:00 dnsmasq[12]: query[A] dzsms.gwm.com.cn from 192.168.2.5\n")
        self.assertEqual(hitlog.collect_status()["state"], "dns_hit")
        with open(self.nginx_log, "w", encoding="utf-8") as f:
            f.write("2026-12-26T14:00:02+08:00|192.168.2.5|dzsms.gwm.com.cn|"
                    "POST /apiv2/car_apk_update HTTP/1.1|200|200|ok\n")
        self.assertEqual(hitlog.collect_status()["state"], "api_hit")
        self.client.get(reverse("gwm_h6_apk_update"))
        status = hitlog.collect_status()
        self.assertEqual(status["state"], "pushed")
        self.assertEqual(status["counts"]["pushed"], 1)
        self.assertEqual(status["api_hits"][0]["apk"], "mgtv_auto.apk")

    def test_hits_status_view(self):
        self.client.get("/mgtv/appUpdate", HTTP_X_FORWARDED_FOR="192.168.2.9")
        resp = self.client.get(reverse("apps.gwm:hits_status"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["state"], "pushed")
        self.assertEqual(data["api_hits"][0]["remote_addr"], "192.168.2.9")
        self.assertEqual(data["api_hits"][0]["channel"], "mango_app_update")

    def test_collect_status_timeline_across_three_formats(self):
        tz = hitlog.local_tzinfo()
        base = datetime(2026, 12, 26, 15, 0, 0, tzinfo=tz)
        t_dns = base.strftime("%b %d %H:%M:%S")
        t_nginx = base.replace(second=2).isoformat()
        t_api = base.replace(second=3).strftime(hitlog.LOG_TIME_FORMAT)
        with open(self.dns_log, "w", encoding="utf-8") as f:
            f.write(f"{t_dns} dnsmasq[10]: query[A] ottupdate.api.mgtv.com from 192.168.65.1\n")
        with open(self.nginx_log, "w", encoding="utf-8") as f:
            f.write(f"{t_nginx}|192.168.65.1|ottupdate.api.mgtv.com|"
                    "POST /mgtv/appUpdate HTTP/1.1|200|200|MangoTV\n")
        with open(self.hit_log, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "time": t_api, "channel": "mango_app_update", "path": "/mgtv/appUpdate",
                "remote_addr": "192.168.65.1", "apk": "mgtv_auto.apk", "result": "hit",
            }, ensure_ascii=False) + "\n")
        timeline = hitlog.collect_status()["timeline"]
        self.assertEqual([e["layer"] for e in timeline], ["DNS", "Nginx", "APK"])
        self.assertEqual(timeline[0]["time"], base.strftime(hitlog.LOG_TIME_FORMAT))
        self.assertEqual(timeline[-1]["time"], t_api)


class TimelineOrderTests(TestCase):
    def test_parse_log_time_normalizes_all_formats(self):
        tz = hitlog.local_tzinfo()
        ref = datetime(2026, 12, 26, 15, 30, 0, tzinfo=tz)
        now = ref.replace(tzinfo=None)
        iso_utc = ref.astimezone(timezone.utc).isoformat()
        e1, s1 = hitlog.parse_log_time(iso_utc, now=now)
        e2, s2 = hitlog.parse_log_time("2026-12-26 15:30:01", now=now)
        e3, s3 = hitlog.parse_log_time("Dec 26 15:30:02", now=now)
        self.assertEqual((s1, s2, s3),
                         ("2026-12-26 15:30:00", "2026-12-26 15:30:01", "2026-12-26 15:30:02"))
        self.assertLess(e1, e2)
        self.assertLess(e2, e3)

    def test_parse_log_time_infers_previous_year(self):
        _, display = hitlog.parse_log_time("Dec 26 15:30:02",
                                           now=datetime(2026, 1, 2, 12, 0, 0))
        self.assertEqual(display, "2025-12-26 15:30:02")

    def test_build_timeline_sorts_by_epoch(self):
        events = hitlog.build_timeline(
            [{"time": "2026-12-26 15:00:02", "epoch": 2,
              "domain": "ottupdate.api.mgtv.com", "remote_addr": "192.168.65.1"}],
            [{"time": "2026-12-26 15:00:03", "epoch": 3,
              "host": "ottupdate.api.mgtv.com", "request": "POST /mgtv/appUpdate",
              "status": "200", "remote_addr": "192.168.65.1"}],
            [{"time": "2026-12-26 15:00:01", "epoch": 1,
              "channel": "mango_app_update", "path": "/mgtv/appUpdate",
              "result": "hit", "apk": "demo.apk", "remote_addr": "192.168.65.1"}],
        )
        self.assertEqual([e["layer"] for e in events], ["APK", "DNS", "Nginx"])
