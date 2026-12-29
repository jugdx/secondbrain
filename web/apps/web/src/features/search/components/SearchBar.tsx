import { useState, type FormEvent, type RefObject } from "react";
import { IconButton } from "@brain/ui";
import { SearchIcon } from "../../../components/layout/icons";
import { useBrain } from "../../graph/model/BrainProvider";

interface SearchBarProps {
  inputRef: RefObject<HTMLInputElement | null>;
  /** Called when the search is cleared (to close the open note). */
  onClear: () => void;
}

export function SearchBar({ inputRef, onClear }: SearchBarProps) {
  const { search, runSearch, clearSearch } = useBrain();
  const [q, setQ] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = q.trim();
    if (trimmed) void runSearch(trimmed);
  };

  const clear = () => {
    setQ("");
    clearSearch();
    onClear();
  };

  return (
    <form
      role="search"
      autoComplete="off"
      onSubmit={submit}
      className="flex min-w-0 max-w-[640px] flex-1 items-center rounded border border-line bg-deep/90 backdrop-blur focus-within:border-muted"
    >
      <input
        ref={inputRef}
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Ask your notes a question"
        aria-label="Question"
        enterKeyHint="search"
        maxLength={500}
        className="h-11 min-w-0 flex-1 bg-transparent px-3.5 text-base text-text outline-none placeholder:text-muted [&::-webkit-search-cancel-button]:hidden"
      />
      {(search || q) && (
        <IconButton label="Clear the search" onClick={clear}>
          ×
        </IconButton>
      )}
      <IconButton label="Search" type="submit">
        <SearchIcon />
      </IconButton>
    </form>
  );
}
