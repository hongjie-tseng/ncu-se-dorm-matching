"""壓力測試使用者模型：學生 95%、宿舍管理員 5%，操作間隔 1～5 秒。由 run_stress.py 執行。"""
import random

from locust import FastHttpUser, between, task

LIFESTYLE = {
    "bedtime_preference": "22點~00點", "ac_usage_preference": "短時間", "preferred_ac_temperature": "25–26°C",
    "snoring": "否", "cleaning_frequency": "每週", "noise_tolerance": "是", "wake_up_preference": "06點~09點",
}


class ApiUser(FastHttpUser):
    abstract = True
    wait_time = between(1, 5)
    network_timeout = 30.0          # 30 秒沒回應視為失敗
    connection_timeout = 30.0
    headers = None

    def call(self, method, path, name=None, ok=(), **kw):
        """ok：屬於正常業務回應、不算失敗的狀態碼。成功回傳 JSON，否則 None。"""
        with self.client.request(method, f"/api{path}", name=f"/api{name or path}", headers=self.headers,
                                 catch_response=True, **kw) as r:
            if r.status_code in (200, 201):
                r.success()
                return r.json()
            if r.status_code in ok:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")
            return None

    def sign_in(self, account, password):
        data = self.call("POST", "/auth/login", json={"account": account, "password": password})
        if data:
            self.headers = {"Authorization": f"Bearer {data['access_token']}"}


class Student(ApiUser):
    weight = 19

    def on_start(self):
        self.account = f"2{random.randrange(10 ** 8):08d}"
        self.applied = False
        self.sign_in(self.account, "student123")

    def ready(self):
        if not self.headers:        # 登入失敗就重試，不拿無效身分打其他 API
            self.sign_in(self.account, "student123")
        return self.headers is not None

    @task(2)
    def apply(self):
        if not self.ready():
            return
        if self.applied:
            self.call("GET", "/applications/mine")
            return
        elig = self.call("GET", "/applications/eligibility")
        if not elig:
            return
        self.call("GET", "/meta/options")
        body = {"dorm_preferences": [d["dormitory_id"] for d in elig["dorm_options"]][:3], "lifestyle": LIFESTYLE,
                "interest_ids": [1, 3, 6], "matching_priority": "生活習慣為主", "privacy_acknowledged": True}
        if self.call("POST", "/applications", json=body):
            self.applied = True

    @task(3)
    def my_applications(self):
        if self.ready():
            self.call("GET", "/applications/mine")

    @task(3)
    def notifications(self):
        if self.ready():
            self.call("GET", "/notifications")


class Admin(ApiUser):
    weight = 1

    def on_start(self):
        self.pending = []
        self.sign_in("admin", "admin123")

    def ready(self):
        if not self.headers:
            self.sign_in("admin", "admin123")
        return self.headers is not None

    @task(3)
    def applications(self):
        if self.ready():
            rows = self.call("GET", "/admin/applications")
            if rows:
                self.pending = [r["application_id"] for r in rows if r["review_status"] == "待審核"]

    @task(2)
    def review(self):
        if self.ready() and self.pending:
            app_id = self.pending.pop(random.randrange(len(self.pending)))
            # 400/409：另一位管理員已先審核，屬正常業務回應
            self.call("POST", f"/admin/applications/{app_id}/review", name="/admin/applications/{id}/review",
                      ok=(400, 409), json={"approve": True})

    @task(1)
    def dormitories(self):
        if self.ready():
            self.call("GET", "/admin/dormitories")

    @task(1)
    def bed_usage(self):
        if self.ready():
            self.call("GET", "/admin/bed-usage")

    @task(1)
    def preflight(self):
        if self.ready():
            self.call("GET", "/admin/matching/preflight")
