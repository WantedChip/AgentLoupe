import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { useSearchStore } from '../../state/searchStore';

interface SearchBarProps {
  placeholder?: string;
  className?: string;
}

export const SearchBar: React.FC<SearchBarProps> = ({
  placeholder = 'Search traces, prompts, tools...',
  className = '',
}) => {
  const openSearch = useSearchStore((state) => state.openSearch);
  const [isMac, setIsMac] = useState<boolean>(false);

  useEffect(() => {
    if (typeof window !== 'undefined' && typeof navigator !== 'undefined') {
      const platform = (navigator as any)?.userAgentData?.platform || navigator.platform || '';
      setIsMac(/Mac|iPhone|iPod|iPad/i.test(platform));
    }
  }, []);

  // Global keyboard shortcut listener for Cmd+K / Ctrl+K and '/'
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // 1. Cmd+K (Mac) or Ctrl+K (Windows/Linux)
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSearch();
        return;
      }

      // 2. '/' shortcut when not typing inside an active input or textarea
      if (e.key === '/' && !e.metaKey && !e.ctrlKey && !e.altKey) {
        const target = e.target as HTMLElement | null;
        const isInputField =
          target &&
          (target.tagName === 'INPUT' ||
            target.tagName === 'TEXTAREA' ||
            target.tagName === 'SELECT' ||
            target.isContentEditable);

        if (!isInputField) {
          e.preventDefault();
          openSearch();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [openSearch]);

  return (
    <button
      type="button"
      className={`search-bar-trigger ${className}`}
      onClick={() => openSearch()}
      title={`Global Search (${isMac ? '⌘K' : 'Ctrl+K'} or /)`}
      aria-label="Open search dialog"
    >
      <Search size={14} className="search-bar-icon" />
      <span className="search-bar-placeholder">{placeholder}</span>
      <kbd className="search-shortcut-badge" aria-label="Keyboard shortcut">
        {isMac ? '⌘K' : 'Ctrl+K'}
      </kbd>
    </button>
  );
};
