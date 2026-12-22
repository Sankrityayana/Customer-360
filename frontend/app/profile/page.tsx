"use client";

import { useEffect, useState } from "react";

import { INPUT_CLASS, LABEL_CLASS } from "@/components/ui/Input";
import { SkeletonBlock } from "@/components/ui/Skeleton";
import { ApiError } from "@/lib/api";
import { getProfile, type Profile } from "@/lib/customers";
import { patch } from "@/lib/session";

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    getProfile()
      .then((data) => {
        setProfile(data);
        setFullName(data.full_name);
        setPhone(data.phone ?? "");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load your profile"),
      );
  }, []);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setMessage("");
    setError("");
    try {
      const updated = await patch<Profile>("/customers/me", { full_name: fullName, phone });
      setProfile(updated);
      setMessage("Profile updated.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save");
    }
  }

  if (error) return <p role="alert" className="text-sm text-rose-600">{error}</p>;
  if (!profile) return <SkeletonBlock className="h-40" />;

  return (
    <div className="mx-auto flex w-full max-w-lg flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Your profile</h1>
      <p className="text-sm text-slate-500">{profile.email}</p>
      <form onSubmit={save} className="flex flex-col gap-4">
        <label className={LABEL_CLASS}>
          Full name
          <input
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            className={INPUT_CLASS}
          />
        </label>
        <label className={LABEL_CLASS}>
          Phone
          <input
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            className={INPUT_CLASS}
          />
        </label>
        <p className="text-xs text-slate-500">
          Email and role are not editable here: they are identity and permission, not profile.
        </p>
        <button
          type="submit"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
        >
          Save
        </button>
        {message ? <p className="text-sm text-emerald-600">{message}</p> : null}
      </form>
    </div>
  );
}
