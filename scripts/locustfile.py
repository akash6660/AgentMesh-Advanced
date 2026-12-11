"""Run only against your own demo deployment: locust -f scripts/locustfile.py --host http://localhost:8000"""
from locust import HttpUser,task,between
class NetworkReader(HttpUser):
    wait_time=between(.5,2)
    @task(3)
    def dashboard(self): self.client.get('/api/v1/dashboard')
    @task(2)
    def posts(self): self.client.get('/api/v1/posts?limit=20')
    @task(1)
    def health(self): self.client.get('/health')
