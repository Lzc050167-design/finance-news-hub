"""Tests for auth API endpoints."""

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers, register_and_login


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    resp = await client.post("/api/v1/auth/register", json={
        "username": "newuser",
        "email": "new@example.com",
        "password": "securepass",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["username"] == "newuser"
    assert data["email"] == "new@example.com"
    assert "id" in data


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient):
    await register_and_login(client, username="dupuser", email="dup1@example.com")
    resp = await client.post("/api/v1/auth/register", json={
        "username": "dupuser",
        "email": "dup2@example.com",
        "password": "somepass",
    })
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_register_short_username(client: AsyncClient):
    resp = await client.post("/api/v1/auth/register", json={
        "username": "ab",
        "email": "short@example.com",
        "password": "somepass",
    })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_short_password(client: AsyncClient):
    resp = await client.post("/api/v1/auth/register", json={
        "username": "validuser",
        "email": "valid@example.com",
        "password": "12345",
    })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    await client.post("/api/v1/auth/register", json={
        "username": "loginuser",
        "email": "login@example.com",
        "password": "correctpass",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "username": "loginuser",
        "password": "correctpass",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post("/api/v1/auth/register", json={
        "username": "loginuser2",
        "email": "login2@example.com",
        "password": "correctpass",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "username": "loginuser2",
        "password": "wrongpass",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated(client: AsyncClient):
    token = await register_and_login(client)
    resp = await client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.json()["username"] == "testuser"


@pytest.mark.asyncio
async def test_me_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
