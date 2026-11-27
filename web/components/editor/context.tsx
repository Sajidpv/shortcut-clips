"use client";
import { createContext, useContext } from "react";
import type { Asset, BrandKit, Template, TranscriptWord } from "@/lib/types";

export interface EditorData {
  clipId: string; projectId: string; templates: Template[]; fonts: string[]; kits: BrandKit[];
  assets: Asset[]; reloadAssets: () => void; reloadKits: () => void; words: TranscriptWord[]; maxEnd: number; setTitle: (t: string) => void;
}
export const EditorCtx = createContext<EditorData | null>(null);
export const useEditorData = () => useContext(EditorCtx)!;
