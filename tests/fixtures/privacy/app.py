import requests


def submit(email, ssn):
    requests.post("https://example.invalid", json={"contact": email})
    print(ssn)
