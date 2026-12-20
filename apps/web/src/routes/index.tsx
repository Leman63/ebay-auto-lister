import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useEffect, useState } from "react";

import { env } from "@/env";

const API = `${env.VITE_API_URL.replace(/\/+$/u, "")}/api/v1`;

type Item = {
  id: string;
  sku: string;
  condition: string;
  quantity: number;
  user_price: number | null;
  status: string;
  ebay_listing_id: string | null;
  ebay_listing_url: string | null;
  error: string | null;
};

type Listing = {
  title: string;
  description: string;
  category_id: string;
  category_name: string | null;
  aspects: Record<string, string[]>;
  price_min: number | null;
  price_max: number | null;
  price: number | null;
  status: string;
  error: string | null;
};

type ItemDetail = { item: Item; photos: string[]; listing: Listing | null };

const CONDITIONS: Record<string, string> = {
  new: "Neuf",
  like_new: "Comme neuf",
  very_good: "Très bon état",
  good: "Bon état",
  acceptable: "Acceptable",
  seller_refurbished: "Reconditionné (vendeur)",
  manufacturer_refurbished: "Reconditionné (fabricant)",
  new_other: "Neuf (autre)",
};

const STATUS_LABELS: Record<string, string> = {
  received: "Reçu",
  generating: "Génération de l'annonce…",
  pending_review: "En attente de validation",
  approved: "Approuvé, publication…",
  published: "Publié sur eBay",
  rejected: "Refusé",
  error: "Erreur",
};

const statusColor: Record<string, string> = {
  received: "bg-gray-200 text-gray-700",
  generating: "bg-blue-100 text-blue-700",
  pending_review: "bg-yellow-100 text-yellow-800",
  approved: "bg-blue-100 text-blue-700",
  published: "bg-green-100 text-green-800",
  rejected: "bg-gray-200 text-gray-600",
  error: "bg-red-100 text-red-700",
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, init);
  if (!response.ok) {
    let message = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // keep the status-based message
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

const Home = () => {
  const [items, setItems] = useState<Item[]>([]);
  const [selected, setSelected] = useState<ItemDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [files, setFiles] = useState<FileList | null>(null);
  const [condition, setCondition] = useState("very_good");
  const [quantity, setQuantity] = useState(1);
  const [price, setPrice] = useState("");

  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [editPrice, setEditPrice] = useState("");

  const refresh = useCallback(async () => {
    try {
      setItems(await api<Item[]>("/items"));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const openItem = useCallback(async (id: string) => {
    try {
      const detail = await api<ItemDetail>(`/items/${id}`);
      setSelected(detail);
      if (detail.listing) {
        setEditTitle(detail.listing.title);
        setEditDescription(detail.listing.description);
        setEditCategory(detail.listing.category_id);
        setEditPrice(
          detail.listing.price?.toString() ??
            (detail.listing.price_max ?? detail.listing.price_min ?? "").toString()
        );
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void refresh();
    const interval = setInterval(() => {
      void refresh();
      if (selected) void openItem(selected.item.id);
    }, 5000);
    return () => clearInterval(interval);
  }, [refresh, selected, openItem]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!files || files.length === 0) {
      setError("Ajoute au moins une photo.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      for (const file of Array.from(files)) form.append("photos", file);
      form.append("condition", condition);
      form.append("quantity", String(quantity));
      if (price !== "") form.append("price", price);
      await api<Item>("/items", { method: "POST", body: form });
      setFiles(null);
      setPrice("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/items/${selected.item.id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: editTitle,
          description: editDescription,
          category_id: editCategory,
          price: Number(editPrice),
        }),
      });
      await refresh();
      await openItem(selected.item.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const reject = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/items/${selected.item.id}/reject`, { method: "POST" });
      await refresh();
      await openItem(selected.item.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-full max-w-3xl flex-col gap-6 p-6">
      <h1 className="text-2xl font-semibold">eBay Auto-Lister</h1>
      <p className="text-sm text-gray-600">
        Dépose les photos d'un objet : l'IA rédige l'annonce et propose un prix, tu valides, et
        l'annonce est publiée sur eBay France.
      </p>

      {error && (
        <p className="rounded bg-red-100 p-2 text-sm text-red-700">{error}</p>
      )}

      <form onSubmit={submit} className="flex flex-col gap-3 rounded border p-4">
        <h2 className="font-medium">Nouvel objet</h2>
        <input
          type="file"
          accept="image/*"
          multiple
          onChange={(e) => setFiles(e.target.files)}
          required
        />
        <div className="flex flex-wrap gap-3">
          <label className="flex items-center gap-2 text-sm">
            État
            <select
              value={condition}
              onChange={(e) => setCondition(e.target.value)}
              className="rounded border p-1"
            >
              {Object.entries(CONDITIONS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm">
            Quantité
            <input
              type="number"
              min={1}
              value={quantity}
              onChange={(e) => setQuantity(Number(e.target.value))}
              className="w-20 rounded border p-1"
            />
          </label>
          <label className="flex items-center gap-2 text-sm">
            Prix souhaité (€, optionnel)
            <input
              type="number"
              min={0}
              step="0.01"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              className="w-28 rounded border p-1"
            />
          </label>
        </div>
        <button
          type="submit"
          disabled={busy}
          className="w-fit rounded bg-black px-4 py-2 text-white disabled:opacity-50"
        >
          {busy ? "Envoi…" : "Envoyer"}
        </button>
      </form>

      <section className="flex flex-col gap-2">
        <h2 className="font-medium">Objets ({items.length})</h2>
        {items.length === 0 && <p className="text-sm text-gray-500">Aucun objet pour l'instant.</p>}
        {items.map((item) => (
          <button
            key={item.id}
            onClick={() => void openItem(item.id)}
            className="flex items-center justify-between rounded border p-3 text-left hover:bg-gray-50"
          >
            <span className="font-mono text-xs">{item.sku}</span>
            <span className={`rounded px-2 py-1 text-xs ${statusColor[item.status] ?? "bg-gray-100"}`}>
              {STATUS_LABELS[item.status] ?? item.status}
            </span>
          </button>
        ))}
      </section>

      {selected && (
        <section className="flex flex-col gap-3 rounded border p-4">
          <h2 className="font-medium">Brouillon pour {selected.item.sku}</h2>
          <div className="flex flex-wrap gap-2">
            {selected.photos.map((src, i) => (
              <img key={i} src={src} alt={`objet ${i + 1}`} className="h-24 w-24 rounded object-cover" />
            ))}
          </div>
          {selected.item.error && (
            <p className="rounded bg-red-100 p-2 text-sm text-red-700">{selected.item.error}</p>
          )}
          {selected.item.ebay_listing_url && (
            <p className="text-sm">
              Annonce publiée :{" "}
              <a className="text-blue-700 underline" href={selected.item.ebay_listing_url} target="_blank" rel="noreferrer">
                {selected.item.ebay_listing_url}
              </a>
            </p>
          )}
          {!selected.listing && selected.item.status !== "published" && selected.item.status !== "rejected" && (
            <p className="text-sm text-gray-500">L'IA génère l'annonce…</p>
          )}
          {selected.listing && selected.listing.status !== "published" && (
            <>
              <label className="flex flex-col gap-1 text-sm">
                Titre (max 80 caractères)
                <input
                  value={editTitle}
                  maxLength={80}
                  onChange={(e) => setEditTitle(e.target.value)}
                  className="rounded border p-2"
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                Description
                <textarea
                  value={editDescription}
                  rows={6}
                  onChange={(e) => setEditDescription(e.target.value)}
                  className="rounded border p-2"
                />
              </label>
              <div className="flex flex-wrap gap-3">
                <label className="flex flex-col gap-1 text-sm">
                  Catégorie eBay (ID)
                  <input
                    value={editCategory}
                    onChange={(e) => setEditCategory(e.target.value)}
                    className="w-40 rounded border p-2"
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Prix (€)
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={editPrice}
                    onChange={(e) => setEditPrice(e.target.value)}
                    className="w-28 rounded border p-2"
                  />
                </label>
              </div>
              {(selected.listing.price_min !== null || selected.listing.price_max !== null) && (
                <p className="text-sm text-gray-600">
                  Prix suggéré par l'IA (annonces similaires sur eBay France) :{" "}
                  {selected.listing.price_min} € – {selected.listing.price_max} €
                </p>
              )}
              {Object.keys(selected.listing.aspects).length > 0 && (
                <p className="text-xs text-gray-500">
                  Attributs détectés :{" "}
                  {Object.entries(selected.listing.aspects)
                    .map(([k, v]) => `${k}: ${v.join(", ")}`)
                    .join(" · ")}
                </p>
              )}
              <div className="flex gap-3">
                <button
                  onClick={approve}
                  disabled={busy || editPrice === ""}
                  className="rounded bg-green-700 px-4 py-2 text-white disabled:opacity-50"
                >
                  Valider et publier sur eBay
                </button>
                <button
                  onClick={reject}
                  disabled={busy}
                  className="rounded bg-gray-300 px-4 py-2 disabled:opacity-50"
                >
                  Refuser
                </button>
              </div>
            </>
          )}
        </section>
      )}
    </main>
  );
};

export const Route = createFileRoute("/")({
  component: Home,
});
