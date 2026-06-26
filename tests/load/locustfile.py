"""Load test (optional). Run against a deployed instance:

    locust -f tests/load/locustfile.py --host https://<service-url>

Exercises the health, chat, and workflow paths under concurrent users.
"""

from __future__ import annotations

from locust import HttpUser, between, task


class MultiAgentUser(HttpUser):
    wait_time = between(1, 3)

    @task(3)
    def health(self) -> None:
        self.client.get("/health")

    @task(2)
    def chat(self) -> None:
        self.client.post("/chat", json={"message": "Summarize the benefits of RAG."})

    @task(1)
    def workflow(self) -> None:
        self.client.post("/workflow", json={"query": "Compare FAISS vs Chroma."})
