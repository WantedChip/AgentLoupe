import { create } from 'zustand';
import { isStandaloneMode } from '../lib/standaloneBundle';

export interface RedactionCategories {
  email: boolean;
  phone: boolean;
  credit_card: boolean;
  api_key: boolean;
  ip_address: boolean;
}

export interface SettingsState {
  redactionEnabled: boolean;
  categories: RedactionCategories;
  isLoading: boolean;
  isSaving: boolean;
  error: string | null;

  fetchSettings: () => Promise<void>;
  updateSettings: (
    enabled?: boolean,
    categories?: Partial<RedactionCategories>
  ) => Promise<void>;
  toggleRedaction: () => Promise<void>;
  toggleCategory: (category: keyof RedactionCategories) => Promise<void>;
  setRedactionStateLocal: (
    enabled: boolean,
    categories?: Partial<RedactionCategories>
  ) => void;
}

export const DEFAULT_CATEGORIES: RedactionCategories = {
  email: true,
  phone: true,
  credit_card: true,
  api_key: true,
  ip_address: true,
};

export const REDACTED_TOKEN_REGEX = /\[REDACTED:([a-zA-Z0-9_]+)\]/g;

/**
 * Checks whether an exact string matches [REDACTED:<category>].
 */
export function isRedactedToken(val: string): boolean {
  if (typeof val !== 'string') return false;
  return /^\[REDACTED:[a-zA-Z0-9_]+\]$/.test(val.trim());
}

/**
 * Checks whether a string contains one or more [REDACTED:<category>] tokens.
 */
export function containsRedactedToken(val: string): boolean {
  if (typeof val !== 'string') return false;
  return /\[REDACTED:[a-zA-Z0-9_]+\]/.test(val);
}

/**
 * Extracts all redacted category names from a string.
 */
export function extractRedactedCategories(val: string): string[] {
  if (typeof val !== 'string') return [];
  const matches = [...val.matchAll(/\[REDACTED:([a-zA-Z0-9_]+)\]/g)];
  return matches.map((m) => m[1]);
}

/**
 * Parses a string into text and redacted token segments for inline pill rendering.
 */
export function parseRedactedSegments(
  text: string
): Array<{ text: string; isRedacted: boolean; category?: string }> {
  if (!text) return [];
  const segments: Array<{ text: string; isRedacted: boolean; category?: string }> = [];
  let lastIndex = 0;
  const regex = new RegExp(REDACTED_TOKEN_REGEX.source, 'g');
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      segments.push({
        text: text.slice(lastIndex, match.index),
        isRedacted: false,
      });
    }
    segments.push({
      text: match[0],
      isRedacted: true,
      category: match[1],
    });
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < text.length) {
    segments.push({
      text: text.slice(lastIndex),
      isRedacted: false,
    });
  }

  return segments;
}

export const useSettingsStore = create<SettingsState>((set, get) => ({
  redactionEnabled: false,
  categories: { ...DEFAULT_CATEGORIES },
  isLoading: false,
  isSaving: false,
  error: null,

  fetchSettings: async () => {
    if (isStandaloneMode()) return;
    set({ isLoading: true, error: null });
    try {
      const res = await fetch('/api/settings');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      set({
        redactionEnabled: !!data.redaction_enabled,
        categories: { ...DEFAULT_CATEGORIES, ...(data.categories || {}) },
        isLoading: false,
      });
    } catch (err: any) {
      set({ error: err.message || 'Failed to fetch settings', isLoading: false });
    }
  },

  updateSettings: async (
    enabled?: boolean,
    newCategories?: Partial<RedactionCategories>
  ) => {
    const current = get();
    const targetEnabled =
      enabled !== undefined ? enabled : current.redactionEnabled;
    const targetCategories: RedactionCategories = {
      ...current.categories,
      ...(newCategories || {}),
    };

    // Optimistic local update
    set({
      redactionEnabled: targetEnabled,
      categories: targetCategories,
      isSaving: true,
      error: null,
    });

    try {
      const res = await fetch('/api/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          redaction_enabled: targetEnabled,
          categories: targetCategories,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      set({
        redactionEnabled: !!data.redaction_enabled,
        categories: { ...DEFAULT_CATEGORIES, ...(data.categories || {}) },
        isSaving: false,
      });
    } catch (err: any) {
      // Revert to prior state on failure
      set({
        redactionEnabled: current.redactionEnabled,
        categories: current.categories,
        error: err.message || 'Failed to update settings',
        isSaving: false,
      });
    }
  },

  toggleRedaction: async () => {
    const current = get().redactionEnabled;
    await get().updateSettings(!current);
  },

  toggleCategory: async (category: keyof RedactionCategories) => {
    const current = get().categories;
    await get().updateSettings(undefined, {
      [category]: !current[category],
    });
  },

  setRedactionStateLocal: (
    enabled: boolean,
    newCategories?: Partial<RedactionCategories>
  ) => {
    set((state) => ({
      redactionEnabled: enabled,
      categories: newCategories
        ? { ...state.categories, ...newCategories }
        : state.categories,
    }));
  },
}));
