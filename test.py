import httpx

resp = httpx.get(
    "https://tadoku.org/japanese/wp-content/uploads/f0040e-danganwobaruni-v3.pdf"
)
print(resp.headers)
