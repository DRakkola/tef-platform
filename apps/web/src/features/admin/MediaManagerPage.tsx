import React, { useState, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Image as ImageIcon,
  Upload,
  Music,
  FileText,
  Trash2,
  Download,
  Play,
  Pause,
  CheckCircle,
} from "lucide-react";
import { AdminLayout } from "./AdminLayout";
import {
  fetchMediaAssets,
  uploadMediaAsset,
  getMediaPresignedUrl,
  deleteMediaAsset,
} from "./api";
import type { MediaAssetItem } from "./types";
import { BankError } from "./questions/bank/BankFeedback";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

import { useSearchParams } from "react-router-dom";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ListeningTranscriptsPanel } from "./media/ListeningTranscriptsPanel";

export const MediaManagerPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "listening" ? "listening" : "library";
  return (
    <AdminLayout headerTitle="Médias et audio">
      <Tabs
        value={tab}
        className="mx-auto max-w-7xl"
        onValueChange={(value) =>
          setParams((previous) => {
            const next = new URLSearchParams(previous);
            next.set("tab", value);
            return next;
          })
        }
      >
        <TabsList
          className="h-auto flex-wrap justify-start"
          aria-label="Médias et audio"
        >
          <TabsTrigger className="min-h-11" value="library">
            Bibliothèque de médias
          </TabsTrigger>
          <TabsTrigger className="min-h-11" value="listening">
            Transcripts d’écoute
          </TabsTrigger>
        </TabsList>
        <TabsContent value="library" className="pt-5">
          <MediaLibraryPanel />
        </TabsContent>
        <TabsContent value="listening" className="pt-5">
          <ListeningTranscriptsPanel />
        </TabsContent>
      </Tabs>
    </AdminLayout>
  );
};

const MediaLibraryPanel: React.FC = () => {
  const [typeFilter, setTypeFilter] = useState("all");
  const client = useQueryClient();
  const media = useQuery({
    queryKey: ["admin-media-assets", typeFilter],
    queryFn: () =>
      fetchMediaAssets({
        media_type: typeFilter === "all" ? undefined : typeFilter,
        page: 1,
        page_size: 50,
      }),
  });
  const assets = media.data?.items ?? [];
  const [msg, setMsg] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  // Upload modal
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadType, setUploadType] = useState("audio");
  const [isUploading, setIsUploading] = useState(false);

  // Audio player preview
  const [playingAssetId, setPlayingAssetId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;

    setIsUploading(true);
    try {
      await uploadMediaAsset(
        selectedFile,
        uploadTitle || selectedFile.name,
        uploadType,
        false,
      );
      setMsg({
        type: "success",
        text: `« ${selectedFile.name} » a été importé.`,
      });
      setUploadModalOpen(false);
      setSelectedFile(null);
      setUploadTitle("");
      void client.invalidateQueries({ queryKey: ["admin-media-assets"] });
    } catch (err: any) {
      setMsg({
        type: "error",
        text: err.message || "Impossible d’importer le fichier.",
      });
    } finally {
      setIsUploading(false);
    }
  };

  const handlePlayAudio = async (asset: MediaAssetItem) => {
    if (playingAssetId === asset.id) {
      if (audioRef.current) {
        audioRef.current.pause();
        setPlayingAssetId(null);
      }
      return;
    }

    try {
      const { url } = await getMediaPresignedUrl(asset.id, 1800);
      setPlayingAssetId(asset.id);
      if (audioRef.current) {
        audioRef.current.src = url;
        await audioRef.current.play();
      }
    } catch {
      setPlayingAssetId(null);
      setMsg({ type: "error", text: "Impossible de lire le fichier audio." });
    }
  };

  const handleDownloadPresigned = async (asset: MediaAssetItem) => {
    try {
      const { url } = await getMediaPresignedUrl(asset.id, 3600);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (err: any) {
      setMsg({
        type: "error",
        text: err.message || "Impossible de créer le lien de téléchargement.",
      });
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!window.confirm(`Supprimer définitivement « ${name} » ?`)) return;
    try {
      await deleteMediaAsset(id);
      setMsg({ type: "success", text: `« ${name} » a été supprimé.` });
      void client.invalidateQueries({ queryKey: ["admin-media-assets"] });
    } catch (err: any) {
      setMsg({
        type: "error",
        text: err.message || "Impossible de supprimer le média.",
      });
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="space-y-5">
      <Card className="rounded-xl shadow-none">
        <CardHeader>
          <CardTitle>Bibliothèque de médias</CardTitle>
          <CardDescription>
            {media.data
              ? `${media.data.total} média(s) dans le stockage privé`
              : "Stockage privé"}
          </CardDescription>
        </CardHeader>
        <CardFooter className="flex-wrap gap-4">
          <Dialog
            open={uploadModalOpen}
            onOpenChange={(open) => {
              if (isUploading) return;
              setUploadModalOpen(open);
              if (open) {
                setMsg(null);
              } else {
                setSelectedFile(null);
                setUploadTitle("");
              }
            }}
          >
            <DialogTrigger asChild>
              <Button className="min-h-11">
                <Upload aria-hidden="true" /> Importer un média
              </Button>
            </DialogTrigger>
            <DialogContent className="max-h-[90dvh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>Importer un média</DialogTitle>
                <DialogDescription>
                  Les fichiers restent privés. Les liens de téléchargement
                  expirent.
                </DialogDescription>
              </DialogHeader>
              <form
                onSubmit={(event) => {
                  setMsg(null);
                  void handleUpload(event);
                }}
                className="space-y-4"
              >
                <div className="space-y-2">
                  <Label htmlFor="media-title">Titre</Label>
                  <Input
                    id="media-title"
                    value={uploadTitle}
                    required
                    maxLength={255}
                    onChange={(event) => setUploadTitle(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="media-type">Type de média</Label>
                  <Select value={uploadType} onValueChange={setUploadType}>
                    <SelectTrigger id="media-type" className="min-h-11">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="audio">Audio</SelectItem>
                      <SelectItem value="image">Image</SelectItem>
                      <SelectItem value="document">Document</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="media-file">Fichier</Label>
                  <Input
                    id="media-file"
                    type="file"
                    required
                    aria-describedby="media-file-hint"
                    onChange={(event) => {
                      const file = event.target.files?.[0] ?? null;
                      setSelectedFile(file);
                      if (file && !uploadTitle)
                        setUploadTitle(file.name.slice(0, 255));
                    }}
                  />
                  <p
                    id="media-file-hint"
                    className="text-sm text-muted-foreground"
                  >
                    Taille maximale de 10 Mo.
                  </p>
                </div>
                {msg?.type === "error" && (
                  <Alert variant="destructive">
                    <AlertTitle>Import impossible</AlertTitle>
                    <AlertDescription>{msg.text}</AlertDescription>
                  </Alert>
                )}
                <DialogFooter>
                  <DialogClose asChild>
                    <Button
                      type="button"
                      variant="outline"
                      className="min-h-11"
                    >
                      Annuler
                    </Button>
                  </DialogClose>
                  <Button
                    type="submit"
                    className="min-h-11"
                    disabled={isUploading}
                  >
                    {isUploading ? "Import en cours…" : "Importer"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
          <div className="flex flex-wrap items-center gap-2">
            <Label htmlFor="media-filter">Type</Label>
            <Select value={typeFilter} onValueChange={setTypeFilter}>
              <SelectTrigger id="media-filter" className="min-h-11">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Tous les médias</SelectItem>
                <SelectItem value="audio">Audio</SelectItem>
                <SelectItem value="image">Images</SelectItem>
                <SelectItem value="document">Documents</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardFooter>
      </Card>

      {msg && !uploadModalOpen && (
        <Alert variant={msg.type === "error" ? "destructive" : "default"}>
          {msg.type === "success" && <CheckCircle aria-hidden="true" />}
          <AlertTitle>
            {msg.type === "error" ? "Action impossible" : "Action terminée"}
          </AlertTitle>
          <AlertDescription>{msg.text}</AlertDescription>
        </Alert>
      )}
      <audio
        ref={audioRef}
        onEnded={() => setPlayingAssetId(null)}
        className="hidden"
      />

      {media.isPending ? (
        <Skeleton
          className="h-36 rounded-xl"
          aria-label="Chargement des médias"
        />
      ) : media.isError ? (
        <BankError error={media.error} onRetry={() => void media.refetch()} />
      ) : assets.length === 0 ? (
        <Alert>
          <AlertTitle>Aucun média</AlertTitle>
          <AlertDescription>
            Importez un fichier ou choisissez un autre type.
          </AlertDescription>
        </Alert>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {assets.map((asset) => {
            const isAudio = asset.media_type === "audio";
            const isPlaying = playingAssetId === asset.id;
            const Icon = isAudio
              ? Music
              : asset.media_type === "image"
                ? ImageIcon
                : FileText;
            return (
              <Card key={asset.id} className="min-w-0 rounded-xl shadow-none">
                <CardHeader>
                  <CardTitle className="flex items-start gap-2 break-all leading-snug">
                    <Icon
                      className="size-5 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                    {asset.title}
                  </CardTitle>
                  <CardDescription className="break-all">
                    {asset.filename}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                  <Badge variant="secondary">{asset.content_type}</Badge>
                  <span>{formatFileSize(asset.file_size)}</span>
                </CardContent>
                <CardFooter className="flex-wrap gap-2">
                  {isAudio && (
                    <Button
                      variant="outline"
                      onClick={() => void handlePlayAudio(asset)}
                      className="min-h-11"
                    >
                      {isPlaying ? (
                        <Pause aria-hidden="true" />
                      ) : (
                        <Play aria-hidden="true" />
                      )}
                      {isPlaying ? "Pause" : "Écouter"}
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    onClick={() => void handleDownloadPresigned(asset)}
                    className="min-h-11"
                  >
                    <Download aria-hidden="true" /> Télécharger
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="destructive"
                    onClick={() => void handleDelete(asset.id, asset.filename)}
                    className="size-11"
                    aria-label={`Supprimer ${asset.title}`}
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                </CardFooter>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
};
