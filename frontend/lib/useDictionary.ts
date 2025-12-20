// frontend/lib/useDictionary.ts

import { useEffect, useState } from "react";
import { dictionaries, DictionaryItem } from "@/lib/api/dictionaries";

export function useTargetTypesDictionary() {
  const [items, setItems] = useState<DictionaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    const run = async () => {
      try {
        setLoading(true);
        setError(null);
        const result = await dictionaries.targetTypes();
        if (!cancelled) {
          setItems(result);
        }
      } catch (err: unknown) {
        console.error("Failed to load target type dictionary", err);
        if (!cancelled) {
          const message =
            err instanceof Error
              ? err.message
              : "Failed to load target type dictionary";
          setError(message);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void run();
    return () => {
      cancelled = true;
    };
  }, []);

  return { items, loading, error };
}
