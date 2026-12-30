import createClient from "openapi-fetch";
import type { paths, components } from "./schema";
import { Capacitor, registerPlugin } from "@capacitor/core";
export type Row = Record<string, any>;
export type Submission = components["schemas"]["Submission"];
export const native = Capacitor.isNativePlatform();
export const Field = registerPlugin<any>("Field");
export const base = native
  ? (import.meta as any).env.VITE_PRIVATE_API || ""
  : "";
export const client = createClient<paths>({ baseUrl: base });
let token = sessionStorage.getItem("session") || "";
export function authorize(t: string) {
  token = t;
  sessionStorage.setItem("session", t);
}
export function headers() {
  return { Authorization: "Bearer " + token };
}
export async function login(login: string, password: string) {
  if (native && !/^https:\/\//.test(base))
    throw Error("Private HTTPS address required at build time");
  const { data, error } = await client.POST("/api/login", {
    body: { login, password },
  });
  if (!data || error) throw Error("Check your account and password");
  const session = data as Row;
  authorize(session.token);
  if (native) await save("session", session);
  return session.user;
}
export async function save(key: string, data: any) {
  if (native) await Field.store({ key, value: JSON.stringify(data) });
}
export async function load(key: string) {
  if (native) return JSON.parse((await Field.load({ key })).value || "null");
}
export async function api(path: string, body?: unknown, blob = false) {
  const isPart = body instanceof Uint8Array;
  const response = await fetch(base + "/api/" + path, {
    method: isPart ? "PUT" : body === undefined ? "GET" : "POST",
    headers: {
      ...headers(),
      "Content-Type": isPart ? "application/octet-stream" : "application/json",
    },
    body: isPart ? (body as BodyInit) : JSON.stringify(body),
  });
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event("expired"));
    const error = Error(
      (await response.json().catch(() => null))?.detail ||
        "Request failed. Retry when connected.",
    );
    throw Object.assign(error, { status: response.status });
  }
  return blob ? response.blob() : response.json();
}
export const fmt = (value: any) =>
  value == null
    ? "Unavailable"
    : Number(value).toLocaleString("en-IN", { maximumFractionDigits: 8 });
export const money = (x: any) => (x == null ? "Unavailable" : "₹" + fmt(x));
export const date = (d: any) =>
  d
    ? new Date(d).toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "Asia/Kolkata",
      })
    : "Unknown";
export const clock = (d: string) =>
  new Date(d).toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }) + " IST";
export const name = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (m) => m.toUpperCase());
export const superuser = (u: Row) =>
  ["District", "DEE", "EE", "EE Tribal Welfare"].includes(u.role);
export function message(e: any) {
  window.dispatchEvent(
    new CustomEvent("notice", { detail: e.message || String(e) }),
  );
}
export async function download(path: string, file: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await api(path, undefined, true));
  a.download = file;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
