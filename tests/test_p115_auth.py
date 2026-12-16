from __future__ import annotations

import unittest
from unittest.mock import patch

from app.p115_auth import (
    P115AuthError,
    check_login,
    create_qr_login,
    exchange_qr_login,
    fetch_profile,
    format_bytes,
    list_login_devices,
    logout_login_device,
    normalize_space,
    normalize_user_info,
    poll_qr_login,
    validate_app,
    vip_expire_text,
    vip_name,
)


class P115AuthNormalizationTests(unittest.TestCase):
    def test_user_info_fields_are_normalized(self) -> None:
        profile = normalize_user_info(
            {
                "user_id": 123456,
                "user_name": "阿影",
                "face": "http://cdn.115.test/avatar.jpg",
                "vip": 2,
                "expire": "2026-12-31",
                "forever": 0,
            }
        )
        self.assertEqual(profile["user_id"], "123456")
        self.assertEqual(profile["user_name"], "阿影")
        self.assertEqual(profile["avatar"], "https://cdn.115.test/avatar.jpg")
        self.assertEqual(profile["vip_level"], 2)
        self.assertEqual(profile["vip_name"], "SVIP")
        self.assertTrue(profile["is_vip"])
        self.assertFalse(profile["vip_forever"])
        self.assertGreater(profile["vip_expire"], 0)

    def test_user_info_accepts_face_object_and_membership_dict(self) -> None:
        profile = normalize_user_info(
            {
                "uid": "9988",
                "nickname": "影友",
                "face": {"face_s": "", "face_m": "//cdn.115.test/m.jpg", "face_l": "//cdn.115.test/l.jpg"},
                "vip": {"level": 1, "forever": 1, "name": "长期VIP"},
            }
        )
        self.assertEqual(profile["user_id"], "9988")
        self.assertEqual(profile["user_name"], "影友")
        self.assertEqual(profile["avatar"], "https://cdn.115.test/l.jpg")
        self.assertEqual(profile["vip_name"], "长期VIP")
        self.assertTrue(profile["vip_forever"])
        self.assertTrue(profile["is_vip"])

    def test_space_normalization_handles_nested_and_flat_shapes(self) -> None:
        nested = normalize_space(
            {
                "space_info": {
                    "all_total": {"size": "1000", "size_format": "1TB"},
                    "all_use": {"size": "250"},
                    "all_remain": {"size": "750"},
                }
            }
        )
        self.assertEqual(
            nested, {"total_size": 1000, "used_size": 250, "remaining_size": 750}
        )
        flat = normalize_space({"total_size": 100, "used_size": 30})
        self.assertEqual(flat["remaining_size"], 70)

    def test_format_helpers(self) -> None:
        self.assertEqual(format_bytes(0), "0 B")
        self.assertEqual(format_bytes(1024), "1.00 KB")
        self.assertEqual(vip_name(0, False), "普通用户")
        self.assertEqual(vip_name(1, False), "VIP")
        self.assertEqual(vip_name(2, True), "长期 SVIP")
        self.assertIn("20", vip_expire_text(1767225600, False))


class FakeQrClient:
    token_responses: list[dict] = []
    statuses: list[int] = []
    result_response: dict = {}
    scan_result_call: tuple | None = None

    @staticmethod
    def login_qrcode_token():
        return FakeQrClient.token_responses.pop(0)

    @staticmethod
    def login_qrcode_scan_status(payload):
        return {"data": {"status": FakeQrClient.statuses.pop(0)}}

    @staticmethod
    def login_qrcode_scan_result(uid, app=""):
        FakeQrClient.scan_result_call = (uid, app)
        return FakeQrClient.result_response


class P115AuthFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeQrClient.token_responses = [
            {
                "data": {
                    "uid": "qr-uid",
                    "time": 1767225600,
                    "sign": "qr-sign",
                    "qrcode": "https://115.com/scan/dg-qr-uid",
                }
            }
        ]
        FakeQrClient.statuses = []
        FakeQrClient.scan_result_call = None
        FakeQrClient.result_response = {
            "data": {
                "cookie": {"UID": "1_A1", "CID": "cid", "SEID": "seid", "KID": "kid"},
                "user_id": "1",
                "user_name": "扫码用户",
                "face": {"face_l": "//cdn.115.test/scan.jpg"},
                "is_vip": 1,
            }
        }

    def test_create_qr_login_returns_session_fields(self) -> None:
        with patch("app.p115_auth._load_client", return_value=FakeQrClient), patch(
            "app.p115_auth._qr_data_url", return_value="data:image/svg+xml;base64,AAA"
        ):
            login = create_qr_login("android")
        self.assertEqual(login["app"], "android")
        self.assertEqual(login["uid"], "qr-uid")
        self.assertEqual(login["sign"], "qr-sign")
        self.assertEqual(login["time"], 1767225600)
        self.assertEqual(login["qrcode"], "https://115.com/scan/dg-qr-uid")
        self.assertTrue(login["image"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(login["expires_in"], 300)

    def test_qr_status_values_are_mapped(self) -> None:
        expected = [
            (0, "waiting"),
            (1, "scanned"),
            (2, "confirmed"),
            (-1, "expired"),
            (-2, "canceled"),
        ]
        with patch("app.p115_auth._load_client", return_value=FakeQrClient):
            for raw, normalized in expected:
                FakeQrClient.statuses = [raw]
                result = poll_qr_login("qr-uid", 1767225600, "qr-sign")
                self.assertEqual(result["status"], normalized)
                self.assertTrue(result["message"])

    def test_exchange_login_collects_credentials_and_basic_profile(self) -> None:
        with patch("app.p115_auth._load_client", return_value=FakeQrClient):
            login = exchange_qr_login("qr-uid", "android")
        self.assertEqual(FakeQrClient.scan_result_call, ("qr-uid", "android"))
        self.assertIn("UID=1_A1", login["cookies"])
        self.assertIn("CID=cid", login["cookies"])
        self.assertIn("SEID=seid", login["cookies"])
        self.assertIn("KID=kid", login["cookies"])
        self.assertEqual(login["profile"]["user_name"], "扫码用户")
        self.assertEqual(login["profile"]["avatar"], "https://cdn.115.test/scan.jpg")
        self.assertTrue(login["profile"]["is_vip"])

    def test_fetch_profile_merges_user_and_capacity(self) -> None:
        class FakeProfileClient:
            def __init__(self, cookies: str):
                self.cookies = cookies
                self.space_payload = None

            def user_info3(self):
                return {
                    "data": {
                        "user_id": "1",
                        "user_name": "阿影",
                        "face": "//cdn.115.test/profile.jpg",
                        "vip": 2,
                        "expire": 1767225600,
                    }
                }

            def fs_index_info(self, payload=0):
                self.space_payload = payload
                return {
                    "data": {
                        "space_info": {
                            "all_total": {"size": 1024 ** 4},
                            "all_use": {"size": 1024 ** 3},
                            "all_remain": {"size": 1024 ** 4 - 1024 ** 3},
                        }
                    }
                }

        client_holder = {}

        def factory(cookies: str):
            client = FakeProfileClient(cookies)
            client_holder["client"] = client
            return client

        with patch("app.p115_auth._load_client", return_value=factory):
            profile = fetch_profile(
                "UID=1_A1; CID=cid; SEID=seid; KID=kid",
                fallback={"user_name": "旧昵称", "avatar": "https://cdn.115.test/old.jpg"},
            )
        self.assertEqual(profile["user_id"], "1")
        self.assertEqual(profile["user_name"], "阿影")
        self.assertEqual(profile["avatar"], "https://cdn.115.test/profile.jpg")
        self.assertEqual(profile["vip_name"], "SVIP")
        self.assertEqual(profile["total_size"], 1024 ** 4)
        self.assertEqual(profile["used_size"], 1024 ** 3)
        self.assertEqual(client_holder["client"].space_payload, 0)

    def test_fetch_profile_reads_vip_from_nav_endpoint(self) -> None:
        class FakeNavClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

            def user_info3(self):
                return {
                    "data": {
                        "user_id": "80000969",
                        "user_name": "会员用户",
                        "face": "//cdn.115.test/vip.jpg",
                        "vip": 1,
                        "expire": "9999-12-31",
                        "forever": 0,
                    }
                }

            def fs_index_info(self, payload=0):
                return {
                    "data": {
                        "space_info": {
                            "all_total": {"size": 100},
                            "all_use": {"size": 25},
                            "all_remain": {"size": 75},
                        }
                    }
                }

        with patch("app.p115_auth._load_client", return_value=FakeNavClient):
            profile = fetch_profile("UID=80000969_A1; CID=cid; SEID=seid")
        self.assertTrue(profile["is_vip"])
        self.assertEqual(profile["vip_level"], 1)
        self.assertTrue(profile["vip_forever"])
        self.assertEqual(profile["vip_name"], "长期 VIP")
        self.assertEqual(
            vip_expire_text(profile["vip_expire"], profile["vip_forever"]),
            "永久有效",
        )

    def test_user_info_falls_back_to_other_methods(self) -> None:
        class FallbackClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

            def user_info3(self):
                raise RuntimeError("endpoint changed")

            def user_info_open(self):
                return {"data": {"user_id": 9, "user_name": "备用昵称"}}

            def fs_index_info(self, payload=0):
                return {"data": {}}

        with patch("app.p115_auth._load_client", return_value=FallbackClient):
            profile = fetch_profile("UID=9_A1; CID=cid; SEID=seid")
        self.assertEqual(profile["user_name"], "备用昵称")

    def test_login_devices_are_sorted_and_logout_uses_ssoent(self) -> None:
        class FakeDevicesClient:
            def __init__(self, cookies: str):
                self.cookies = cookies
                self.logout_call = None

            def login_devices(self):
                return {
                    "data": {
                        "list": [
                            {
                                "ssoent": "F1",
                                "name": "旧手机",
                                "is_current": 0,
                                "utime": 1700000000,
                                "ip": "1.2.3.4",
                                "city": "上海",
                                "is_unusual": 1,
                            },
                            {
                                "ssoent": "P7",
                                "name": "当前电脑",
                                "is_current": 1,
                                "utime": 1760000000,
                            },
                            {
                                "ssoent": "A1",
                                "name": "网页端",
                                "is_current": 0,
                                "utime": 1750000000,
                            },
                        ]
                    }
                }

            def logout_by_ssoent(self, payload, app="web"):
                self.logout_call = (payload, app)
                return {"state": 1}

        holder = {}

        def factory(cookies: str):
            client = FakeDevicesClient(cookies)
            holder["client"] = client
            return client

        with patch("app.p115_auth._load_client", return_value=factory):
            devices = list_login_devices("UID=1_A1; CID=cid; SEID=seid")
            self.assertEqual([item["ssoent"] for item in devices], ["P7", "A1", "F1"])
            self.assertTrue(devices[0]["is_current"])
            self.assertEqual(devices[2]["ip"], "1.2.3.4")
            self.assertEqual(devices[2]["city"], "上海")
            self.assertTrue(devices[2]["is_unusual"])
            self.assertTrue(devices[2]["login_at"].endswith("Z"))
            logout_login_device("UID=1_A1; CID=cid; SEID=seid", "F1")
        self.assertEqual(
            holder["client"].logout_call, ({"ssoent": "F1"}, "web")
        )

    def test_device_validation(self) -> None:
        self.assertEqual(validate_app(""), "android")
        self.assertEqual(validate_app("android"), "android")
        with self.assertRaises(P115AuthError):
            validate_app("not-a-real-device")

    def test_login_status_check(self) -> None:
        class FakeStatusClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

            def login_status(self):
                return True

        with patch("app.p115_auth._load_client", return_value=FakeStatusClient):
            self.assertTrue(check_login("UID=1_A1; CID=cid; SEID=seid"))
        self.assertFalse(check_login(""))


if __name__ == "__main__":
    unittest.main()
