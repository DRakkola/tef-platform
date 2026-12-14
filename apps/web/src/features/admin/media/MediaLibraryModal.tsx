import { AudioPlayer } from "@/components/common/AudioPlayer";
import React, { useEffect, useRef, useState } from "react";
import {
  Search,
  Music,
  Image as ImageIcon,
  Check,
  Loader2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { fetchMediaAssets, getMediaPresignedUrl } from "../api";
import type { MediaAssetItem } from "../types";

interface MediaLibraryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelect: (asset: MediaAssetItem, presignedUrl?: string) => void;
  allowedMediaType?: "audio" | "image";
  triggerRef: React.RefObject<HTMLButtonElement | null>;
}

export const MediaLibraryModal: React.FC<MediaLibraryModalProps> = ({
  isOpen,
  onClose,
  onSelect,
  allowedMediaType,
  triggerRef,
}) => {
  const [assets, setAssets] = useState<MediaAssetItem[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [mediaTypeFilter, setMediaTypeFilter] = useState<
    "all" | "audio" | "image"
  >(allowedMediaType || "all");
  const [selectedAsset, setSelectedAsset] = useState<MediaAssetItem | null>(
    null,
  );
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const pendingPreview = useRef(0);

  useEffect(() => {
    if (isOpen) {
      loadAssets();
    }
  }, [isOpen, mediaTypeFilter]);

  const loadAssets = async () => {
    setIsLoading(true);
    try {
      const data = await fetchMediaAssets({
        media_type: mediaTypeFilter !== "all" ? mediaTypeFilter : undefined,
        page: 1,
        page_size: 100,
      });
      setAssets(data.items || []);
    } catch {
      setAssets([]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleAssetClick = async (asset: MediaAssetItem) => {
    const requestId = ++pendingPreview.current;
    setSelectedAsset(asset);
    setPreviewUrl(null);
    try {
      const res = await getMediaPresignedUrl(asset.id);
      if (requestId === pendingPreview.current) setPreviewUrl(res.url);
    } catch {
      if (requestId === pendingPreview.current) setPreviewUrl(null);
    }
  };

  const handleConfirm = () => {
    if (selectedAsset) {
      onSelect(selectedAsset, previewUrl || undefined);
      onClose();
    }
  };

  if (!isOpen) return null;

  const filteredAssets = assets.filter(
    (a) =>
      a.title.toLowerCase().includes(search.toLowerCase()) ||
      a.filename.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent
        hideClose
        className="flex max-h-[85dvh] w-[calc(100%-2rem)] max-w-3xl flex-col gap-0 overflow-hidden rounded-2xl p-0"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          triggerRef.current?.focus();
        }}
      >
        {/* Header */}
        <DialogHeader className="border-b border-border p-4 text-left">
          <DialogTitle>Bibliothèque de médias</DialogTitle>
          <DialogDescription>
            Sélectionnez un fichier audio ou une image.
          </DialogDescription>
        </DialogHeader>

        {/* Filter bar */}
        <div className="p-3 border-b border-border bg-muted/20 flex flex-col sm:flex-row items-center gap-3">
          <div className="relative flex-1 w-full">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Rechercher un média"
              placeholder="Rechercher par titre ou nom de fichier..."
              className="pl-9 h-9 text-xs"
            />
          </div>

          {!allowedMediaType && (
            <div className="flex items-center gap-1">
              {(["all", "audio", "image"] as const).map((t) => (
                <Button
                  key={t}
                  type="button"
                  onClick={() => setMediaTypeFilter(t)}
                  variant={mediaTypeFilter === t ? "default" : "ghost"}
                  aria-pressed={mediaTypeFilter === t}
                  className="min-h-11"
                >
                  {t === "all" ? "Tous" : t === "audio" ? "Audio" : "Images"}
                </Button>
              ))}
            </div>
          )}
        </div>

        {/* Assets Grid */}
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {isLoading ? (
            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground text-xs gap-2">
              <Loader2 className="h-6 w-6 animate-spin text-primary" />
              Chargement des médias...
            </div>
          ) : filteredAssets.length === 0 ? (
            <div className="text-center py-16 text-muted-foreground text-xs">
              Aucun média trouvé. Téléversez un nouveau fichier directement
              depuis l'éditeur.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              {filteredAssets.map((asset) => {
                const isSelected = selectedAsset?.id === asset.id;
                return (
                  <Button
                    key={asset.id}
                    type="button"
                    variant="outline"
                    aria-pressed={isSelected}
                    onClick={() => handleAssetClick(asset)}
                    className={`relative h-auto min-w-0 items-stretch justify-between gap-2 whitespace-normal rounded-xl p-3 text-left text-xs flex-col ${
                      isSelected
                        ? "border-primary bg-primary/5 ring-2 ring-primary/40 shadow-xs"
                        : "border-border bg-card hover:border-primary/40"
                    }`}
                  >
                    <div className="flex items-start gap-2.5">
                      <div className="p-2 rounded-lg bg-muted text-primary shrink-0">
                        {asset.media_type === "audio" ? (
                          <Music className="h-4 w-4" />
                        ) : (
                          <ImageIcon className="h-4 w-4" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div
                          className="font-semibold text-foreground truncate"
                          title={asset.title}
                        >
                          {asset.title}
                        </div>
                        <div
                          className="text-2xs text-muted-foreground truncate"
                          title={asset.filename}
                        >
                          {asset.filename}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between text-2xs text-muted-foreground pt-1 border-t border-border/40">
                      <span className="uppercase font-mono font-semibold">
                        {asset.media_type}
                      </span>
                      <span>
                        {(asset.file_size / 1024 / 1024).toFixed(1)} MB
                      </span>
                    </div>

                    {isSelected && (
                      <div className="absolute top-2 right-2 bg-primary text-primary-foreground rounded-full p-0.5">
                        <Check className="h-3 w-3" />
                      </div>
                    )}
                  </Button>
                );
              })}
            </div>
          )}
        </div>

        {/* Selected Preview Footer */}
        <DialogFooter className="flex-col gap-3 border-t border-border bg-surface-muted p-3 sm:flex-row sm:items-center">
          {selectedAsset && previewUrl && (
            <div className="min-w-0 flex-1 text-xs">
              <span className="font-semibold text-foreground truncate block">
                {selectedAsset.title}
              </span>
              {selectedAsset.media_type === "audio" ? (
                <AudioPlayer
                  variant="inline"
                  className="mt-1"
                  title={selectedAsset.title}
                  src={previewUrl}
                />
              ) : (
                <img
                  src={previewUrl}
                  alt={selectedAsset.title}
                  className="h-12 w-auto object-cover rounded mt-1 border border-border"
                />
              )}
            </div>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            <DialogClose asChild>
              <Button type="button" variant="outline" className="min-h-11">
                Fermer
              </Button>
            </DialogClose>
            {selectedAsset && previewUrl && (
              <Button
                type="button"
                onClick={handleConfirm}
                className="min-h-11 gap-1.5"
              >
                <Check className="size-4" aria-hidden="true" /> Sélectionner ce
                média
              </Button>
            )}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
