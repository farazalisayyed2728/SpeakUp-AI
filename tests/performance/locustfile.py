from locust import HttpUser, between, task


class SpeakUpLoadUser(HttpUser):
    wait_time = between(1, 3)

    @task(3)
    def landing_and_health(self):
        self.client.get("/", name="landing")
        self.client.get("/health/ready/", name="readiness")

    @task(2)
    def login_page(self):
        self.client.get("/accounts/login/", name="login page")
