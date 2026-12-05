```python
def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id), # subject; must be a string
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes)
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)
```

**The** `payload` **is entirely structured by the developer.**


## 1. Who defines the payload?\

```python
payload = {
    "sub": str(user_id),
    "iat": now,
    "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
}
```
You, as the developer, decide:
- Which claims (fields) to include.
- What values those claims should contain.
- How long the token should remain valid.
- What information should identify the user.

## 2. Then what does jwt.encode() do?

```python
return jwt.encode(
    payload,
    settings.secret_key,
    algorithm=settings.algorithm
)

```
The JWT library (PyJWT) takes your dictionary and:
1. Converts the payload into JSON.
2. Encodes it using Base64URL.
3. Creates a cryptographic signature using your secret key and specified algorithm.
4. Returns the resulting JWT string.

## 3. Are these fields mandatory?

Some JWT claims have standard meanings, but most are optional.

| Claim | Meaning | Mandatory? |
| :--- | :--- | :--- |
| `sub` | Subject (usually user ID) | No, but commonly used |
| `iat` | Issued At | No |
| `exp` | Expiration time | No, but strongly recommended |
| `iss` | Issuer | No |
| `aud` | Audience | No |


These are standardized JWT claims (RFC 7519).


## user authentication and JWT generation.

1. **User sends login credentials**

For example:

```JSON
{
    "username": "aman@gmail.com",
    "password": "mypassword"
}
```
This is the request body sent by the user.

2. **Your application authenticates the user**

Your login endpoint:
- Finds the user in the database.
- Verifies the password.
- If credentials are valid, retrieves the user's ID.

3. **Your application generates the JWT**

```python
access_token = create_access_token(user.id)
```

```python
payload = {
    "sub": str(user_id),
    "iat": now,
    "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
}
```
Notice something important:

**The JWT payload is not automatically generated from the user's request body.**

The developer decides what information goes into it. In this case, you're passing the authenticated user's ID.

**Remember this distinction:**
- The user's credentials help establish their identity. Your application uses that verified identity to construct the JWT payload. The JWT library then signs that payload using your secret key and algorithm.

## Token structure

A JWT consists of three parts,

`
HEADER.PAYLOAD.SIGNATURE
`

Here's what each part contains:
1. **Header**: Specifies the token type (JWT) and signing algorithm (HS256).
2. **Payload**: The claims defined by the developer (sub, iat, exp, etc.).
3. **Signature**: Generated using the encoded header, encoded payload, secret key and algorithm.

**Conceptually**:
The token is signed using `Signature = HMAC-SHA256( Base64URL(Header) + "." + Base64URL(Payload), Secret Key )`.

**So the final token is:**
            JWT = Header + Payload + Signature

**Important**: The secret key is not directly included in the token. It is used to generate the signature and later verify the token's authenticity.

**The header and payload are generally created by your server (provider), not the client.**
application (server/provider) creates all three parts:
- Header: Specifies the algorithm, e.g. HS256.
- Payload: Contains claims such as user ID and expiration time.
- Secret key: Kept securely on the server.
- Signature: Generated using the header, payload and secret key.

## When validating the token
The client sends the JWT with subsequent requests:

`Authorization: Bearer <JWT>`

Your server then:
1. Extracts the header and payload.
2. Uses the secret key to independently calculate the signature.
3. Compares the calculated signature with the signature in the received token.
4. Checks claims such as expiration (exp).

**Who holds what?**


| Component | Client | Server |
| :--- | :--- | :--- |
| `Header` | Has JWT | Has JWT |
| `Payload` | Has JWT | Has JWT |
| `Signature` | Has JWT | Has JWT |
| `Secret key` | No | Yes |


The client possesses the complete JWT, including its signature, but **never needs to know the secret key.**

The secret key allows your server to verify that the token was signed by someone possessing that key and that its contents haven't been tampered with.

One more thing: JWT signatures **establish integrity and authenticity**, **not confidentiality**. The **client can decode and read the payload.**


## Limitations to know about

- A stateless JWT can't be revoked before it expires, which is why the lifetime is short (30 minutes). Longer sessions normally use a refresh token, which is a later addition.
- Logout is currently just the client discarding the token.
- Without HTTPS, the token and password are readable in transit, so this is where the local mkcert setup pays off.
