/* Documents of a lease: contract, amendments, handover reports, settlements. Private files. */
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import {
  Download,
  Eye,
  EyeOff,
  FileSignature,
  FileText,
  MoreHorizontal,
  Pencil,
  Send,
  Trash2,
  Upload,
} from "lucide-react";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Button as UiButton } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button, Field, Notice, Panel, SelectField, ToneBadge } from "./app-ui";
import { DocumentDialog } from "./DocumentDialog";
import { fileSize, signatureBadge } from "../lib/documents";
import { ApiError, api } from "../lib/api";
import { formatDate } from "../lib/format";
import type {
  Amendment,
  DocumentKind,
  Lease,
  LeaseDocument,
} from "../lib/types";
import { useApi } from "../lib/useApi";
import { useSubmit } from "../lib/useSubmit";

const DOCUMENT_KINDS: [DocumentKind, string][] = [
  ["contract", "Nájemní smlouva"],
  ["amendment", "Dodatek"],
  ["handover", "Předávací protokol"],
  ["settlement", "Vyúčtování"],
  ["other", "Jiný dokument"],
];

function uploadError(e: unknown) {
  if (e instanceof ApiError && e.data && typeof e.data === "object") {
    const data = e.data as Record<string, unknown>;
    const first =
      data.file ?? data.signature ?? data.amendment ?? data.kind ?? data.title;
    if (first) return String(Array.isArray(first) ? first[0] : first);
  }
  return "nahrání selhalo";
}

/** An unsigned PDF (or one whose last request was declined) can be sent for signing. */
function canRequestSignature(doc: LeaseDocument) {
  return doc.content_type === "application/pdf" && !doc.locked;
}

export function LeaseDocuments({
  base,
  contact,
}: {
  base: string;
  contact: Lease["contact_detail"];
}) {
  const url = `${base}documents/`;
  const { data: documents, error, reload } = useApi<LeaseDocument[]>(url);
  const { data: amendments } = useApi<Amendment[]>(`${base}amendments/`);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState<LeaseDocument | null>(null);
  const [deleting, setDeleting] = useState<LeaseDocument | null>(null);
  // `n` remounts the dialog on every opening, so it starts in the requested mode.
  // A link from Přehled (?dokument=ID, with &podpis=1 for the request) opens the document right away.
  const [params, setParams] = useSearchParams();
  const [opened, setOpened] = useState(() => ({
    id: params.get("dokument") || null,
    request: params.get("podpis") === "1",
    n: 0,
  }));
  const detail = documents?.find((d) => d.id === opened.id) ?? null;
  const openDetail = (id: string, request = false) =>
    setOpened((o) => ({ id, request, n: o.n + 1 }));

  const done = (text: string) => {
    setEditing(null);
    setDeleting(null);
    setMessage(text);
    void reload();
  };

  async function togglePublished(doc: LeaseDocument) {
    await api(`${url}${doc.id}/`, {
      method: "PATCH",
      json: { published: !doc.published },
    });
    done(
      doc.published
        ? `${doc.title} je skrytý před nájemníkem.`
        : `${doc.title} uvidí nájemník v portálu.`,
    );
  }

  return (
    <Panel aria-labelledby="documents-heading" className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2
            id="documents-heading"
            className="font-display text-2xl font-bold"
          >
            Dokumenty
          </h2>
          <p className="text-sm text-muted-foreground">
            Smlouva, dodatky, předávací protokoly a vyúčtování. Soubory jsou
            soukromé, nájemník uvidí jen zveřejněné.
          </p>
        </div>
        <Button variant="secondary" onClick={() => setUploading(true)}>
          <Upload aria-hidden="true" />
          Nahrát dokumenty
        </Button>
      </div>

      {message && <Notice tone="success">{message}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}

      {documents?.length === 0 && (
        <p className="text-muted-foreground">Zatím žádné dokumenty.</p>
      )}
      {documents && documents.length > 0 && (
        <div className="overflow-hidden rounded-lg ring-1 ring-border">
          <Table aria-label="Dokumenty ke smlouvě">
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Dokument</TableHead>
                <TableHead className="hidden md:table-cell">Typ</TableHead>
                <TableHead>Podpis</TableHead>
                <TableHead className="hidden xl:table-cell">Nahráno</TableHead>
                <TableHead className="hidden xl:table-cell">Nájemník</TableHead>
                <TableHead className="pr-4 text-right">
                  <span className="sr-only">Akce</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {documents.map((doc) => {
                const badge = signatureBadge(doc.signature);
                const canRequest = canRequestSignature(doc);
                // The tenant has to read what she signs: no hiding while the request is open (#72).
                const waiting = doc.signature?.status === "pending";
                return (
                  <TableRow key={doc.id}>
                    <TableCell className="min-w-56 py-3 pl-4 whitespace-normal">
                      <div className="flex items-start gap-3">
                        <FileText
                          aria-hidden="true"
                          className="mt-0.5 size-5 shrink-0 text-muted-foreground"
                        />
                        <div className="min-w-0">
                          <button
                            type="button"
                            onClick={() => openDetail(doc.id)}
                            className="inline-flex min-h-6 items-center text-left font-semibold [overflow-wrap:anywhere] hover:underline"
                          >
                            {doc.title}
                          </button>
                          <p className="text-sm text-muted-foreground">
                            <span className="md:hidden">
                              {doc.kind_label} ·{" "}
                            </span>
                            {[
                              doc.amendment_label,
                              doc.original_name.split(".").pop()?.toUpperCase(),
                              fileSize(doc.size),
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                          {canRequest && (
                            <Button
                              variant="secondary"
                              size="sm"
                              className="mt-2 md:hidden"
                              aria-label={`Vyžádat podpis: ${doc.title}`}
                              onClick={() => openDetail(doc.id, true)}
                            >
                              <Send aria-hidden="true" />
                              Vyžádat podpis
                            </Button>
                          )}
                        </div>
                      </div>
                    </TableCell>
                    <TableCell className="hidden md:table-cell">
                      {doc.kind_label}
                    </TableCell>
                    <TableCell className="whitespace-normal">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        {badge ? (
                          <ToneBadge tone={badge.tone}>{badge.label}</ToneBadge>
                        ) : (
                          <span className="text-muted-foreground">
                            Bez podpisu
                          </span>
                        )}
                        {canRequest && (
                          <Button
                            variant="secondary"
                            size="sm"
                            className="hidden md:inline-flex"
                            aria-label={`Vyžádat podpis: ${doc.title}`}
                            onClick={() => openDetail(doc.id, true)}
                          >
                            <Send aria-hidden="true" />
                            Vyžádat podpis
                          </Button>
                        )}
                      </div>
                    </TableCell>
                    <TableCell className="hidden tabular xl:table-cell">
                      {formatDate(doc.created_at.slice(0, 10))}
                    </TableCell>
                    <TableCell className="hidden xl:table-cell">
                      {doc.published ? (
                        <ToneBadge tone="info">Vidí</ToneBadge>
                      ) : (
                        <span className="text-muted-foreground">Nevidí</span>
                      )}
                    </TableCell>
                    <TableCell className="pr-4 text-right">
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <UiButton
                            variant="ghost"
                            size="icon"
                            aria-label={`Akce pro ${doc.title}`}
                          >
                            <MoreHorizontal aria-hidden="true" />
                          </UiButton>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => openDetail(doc.id)}>
                            <FileSignature aria-hidden="true" />
                            Detail a podpis
                          </DropdownMenuItem>
                          {canRequest && (
                            <DropdownMenuItem
                              onSelect={() => openDetail(doc.id, true)}
                            >
                              <Send aria-hidden="true" />
                              Vyžádat podpis
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem asChild>
                            <a href={doc.url}>
                              <Download aria-hidden="true" />
                              Stáhnout
                            </a>
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => setEditing(doc)}>
                            <Pencil aria-hidden="true" />
                            Upravit
                          </DropdownMenuItem>
                          {doc.published && waiting ? (
                            <DropdownMenuItem disabled>
                              <EyeOff aria-hidden="true" />
                              Skrýt půjde po podpisu
                            </DropdownMenuItem>
                          ) : (
                            <DropdownMenuItem
                              onSelect={() => void togglePublished(doc)}
                            >
                              {doc.published ? (
                                <EyeOff aria-hidden="true" />
                              ) : (
                                <Eye aria-hidden="true" />
                              )}
                              {doc.published
                                ? "Skrýt před nájemníkem"
                                : "Zveřejnit nájemníkovi"}
                            </DropdownMenuItem>
                          )}
                          {!doc.locked && (
                            <DropdownMenuItem
                              variant="destructive"
                              onSelect={() => setDeleting(doc)}
                            >
                              <Trash2 aria-hidden="true" />
                              Smazat
                            </DropdownMenuItem>
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      )}

      <UploadDialog
        open={uploading}
        url={url}
        contact={contact}
        amendments={amendments ?? []}
        onClose={() => setUploading(false)}
        onUploaded={(text) => {
          setMessage(text);
          void reload();
        }}
      />
      <EditDocumentDialog
        document={editing}
        url={url}
        amendments={amendments ?? []}
        onClose={() => setEditing(null)}
        onDone={done}
      />
      <DocumentDialog
        key={opened.n}
        document={detail}
        startWithRequest={opened.request}
        url={url}
        contact={contact}
        onClose={() => {
          setOpened((o) => ({ ...o, id: null }));
          if (params.has("dokument")) setParams({}, { replace: true });
        }}
        onChanged={reload}
      />
      <DeleteDocumentDialog
        document={deleting}
        url={url}
        onClose={() => setDeleting(null)}
        onDone={done}
      />
    </Panel>
  );
}

type UploadSigning = "none" | "request" | "signed";

/** Upload one or more files with the same type; send them for signing, or mark them as already signed. */
function UploadDialog({
  open,
  url,
  contact,
  amendments,
  onClose,
  onUploaded,
}: {
  open: boolean;
  url: string;
  contact: Lease["contact_detail"];
  amendments: Amendment[];
  onClose: () => void;
  onUploaded: (message: string) => void;
}) {
  const [kind, setKind] = useState<DocumentKind>("contract");
  const [amendment, setAmendment] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [signing, setSigning] = useState<UploadSigning>("none");
  const [signNow, setSignNow] = useState(false);
  const [published, setPublished] = useState(true);
  const [signedOn, setSignedOn] = useState("");
  const [progress, setProgress] = useState("");
  const [failed, setFailed] = useState<string[]>([]);
  const [missing, setMissing] = useState("");

  function choose(list: File[]) {
    setFiles(list);
    setMissing("");
    setFailed([]);
  }

  function reset() {
    setFiles([]);
    setFailed([]);
    setMissing("");
    setSigning("none");
    setSignNow(false);
    setPublished(true);
    setSignedOn("");
    setAmendment("");
  }

  function close() {
    if (progress) return;
    reset();
    onClose();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!files.length) {
      setMissing("Vyberte aspoň jeden soubor.");
      return;
    }
    const errors: string[] = [];
    for (const [i, file] of files.entries()) {
      setProgress(`Nahrávám ${i + 1} z ${files.length}…`);
      const body = new FormData();
      body.append("file", file);
      body.append("kind", kind);
      if (amendment) body.append("amendment", amendment);
      body.append("published", published || signing === "request" ? "1" : "0");
      if (signing === "signed") {
        body.append("signed", "1");
        if (signedOn) body.append("signed_on", signedOn);
      }
      if (signing === "request") {
        body.append("request_signature", "1");
        if (signNow) body.append("sign_now", "1");
      }
      try {
        await api(url, { method: "POST", body });
      } catch (e) {
        errors.push(`${file.name}: ${uploadError(e)}`);
      }
    }
    setProgress("");
    const ok = files.length - errors.length;
    if (ok) {
      const count = `${ok} ${ok === 1 ? "dokument" : ok < 5 ? "dokumenty" : "dokumentů"}`;
      onUploaded(
        signing === "request"
          ? `Nahráno ${count}${signNow ? ", podepsáno" : ""} a odesláno k podpisu na ${contact?.email}.`
          : `Nahráno ${count}.`,
      );
    }
    if (errors.length) {
      // Keep the dialog open with just the files that failed.
      setFailed(errors);
      setFiles(
        files.filter((f) =>
          errors.some((line) => line.startsWith(`${f.name}:`)),
        ),
      );
    } else {
      reset();
      onClose();
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-lg">
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Nahrát dokumenty</DialogTitle>
            <DialogDescription>
              PDF, DOCX, JPG nebo PNG do 20 MB. Můžete vybrat více souborů
              najednou.
            </DialogDescription>
          </DialogHeader>
          {failed.length > 0 && (
            <Notice tone="danger">
              {failed.map((line) => (
                <span key={line} className="block">
                  {line}
                </span>
              ))}
            </Notice>
          )}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="document-upload">Soubory</Label>
            <input
              id="document-upload"
              type="file"
              multiple
              accept=".pdf,.docx,.jpg,.jpeg,.png"
              aria-invalid={Boolean(missing) || undefined}
              aria-describedby={missing ? "document-upload-error" : undefined}
              onChange={(e) => choose([...(e.target.files ?? [])])}
              className="peer sr-only"
            />
            <label
              htmlFor="document-upload"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                choose([...e.dataTransfer.files]);
              }}
              className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-border bg-muted/40 p-4 text-center peer-focus-visible:ring-2 peer-focus-visible:ring-ring hover:bg-muted"
            >
              <Upload
                aria-hidden="true"
                className="size-5 text-muted-foreground"
              />
              <span className="font-medium">
                {files.length === 0
                  ? "Vyberte soubory nebo je sem přetáhněte"
                  : files.length === 1
                    ? files[0].name
                    : `Vybráno ${files.length} souborů`}
              </span>
              {files.length > 0 && (
                <span className="text-sm text-muted-foreground">
                  Kliknutím vyberete jiné
                </span>
              )}
            </label>
            {missing && (
              <p id="document-upload-error" className="text-sm text-danger-fg">
                {missing}
              </p>
            )}
            {files.length > 1 && (
              <ul className="text-sm text-muted-foreground">
                {files.map((f) => (
                  <li key={f.name}>
                    {f.name} · {fileSize(f.size)}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <SelectField
            label="Typ"
            name="document-kind"
            id="document-kind"
            value={kind}
            onChange={(e) => setKind(e.target.value as DocumentKind)}
          >
            {DOCUMENT_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {amendments.length > 0 && (
            <SelectField
              label="K dodatku (nepovinné)"
              name="document-amendment"
              id="document-amendment"
              value={amendment}
              onChange={(e) => setAmendment(e.target.value)}
            >
              <option value="">Bez dodatku</option>
              {amendments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                </option>
              ))}
            </SelectField>
          )}
          <fieldset className="grid gap-1">
            <legend className="mb-1 text-sm font-medium">Podpis</legend>
            <RadioGroup
              value={signing}
              onValueChange={(v) => setSigning(v as UploadSigning)}
              className="gap-0"
            >
              {(
                [
                  ["none", "Bez podpisu"],
                  ["request", "Vyžádat podpis od nájemníka"],
                  ["signed", "Dokumenty jsou už podepsané"],
                ] as const
              ).map(([value, label]) => (
                <div key={value} className="flex min-h-11 items-center gap-2">
                  <RadioGroupItem
                    value={value}
                    id={`upload-signing-${value}`}
                  />
                  <Label
                    htmlFor={`upload-signing-${value}`}
                    className="text-base font-normal"
                  >
                    {label}
                  </Label>
                </div>
              ))}
            </RadioGroup>
          </fieldset>
          {signing === "request" && (
            <div className="space-y-2 rounded-lg p-3 ring-1 ring-border">
              {contact?.email ? (
                <p className="text-sm">
                  Jen PDF. Podepisují obě strany: {contact.name} v portálu
                  nájemníka (upozornění dostane na {contact.email}
                  {contact.portal_status === "none" &&
                    " i s pozvánkou do portálu"}
                  ), vy v aplikaci. Dokument se zamkne a po podpisu půjde
                  stáhnout jen podepsané PDF.
                </p>
              ) : (
                <Notice tone="danger">
                  Kontaktní osoba smlouvy nemá e-mail. Doplňte ho u nájemníka.
                </Notice>
              )}
              <div className="flex min-h-11 items-center gap-2">
                <Checkbox
                  id="upload-sign-now"
                  checked={signNow}
                  onCheckedChange={(v) => setSignNow(v === true)}
                />
                <Label
                  htmlFor="upload-sign-now"
                  className="text-base font-normal"
                >
                  Podepsat hned za pronajímatele
                </Label>
              </div>
            </div>
          )}
          <div className="flex min-h-11 items-center gap-2">
            <Checkbox
              id="upload-published"
              checked={published || signing === "request"}
              disabled={signing === "request"}
              onCheckedChange={(v) => setPublished(v === true)}
            />
            <Label htmlFor="upload-published" className="text-base font-normal">
              Zveřejnit nájemníkovi v portálu
              {signing === "request" && (
                <span className="text-muted-foreground"> (k podpisu vždy)</span>
              )}
            </Label>
          </div>
          {signing === "signed" && (
            <Field
              label="Podepsáno dne (nepovinné)"
              name="upload-signed-on"
              id="upload-signed-on"
              type="date"
              value={signedOn}
              onChange={(e) => setSignedOn(e.target.value)}
            />
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="secondary"
              onClick={close}
              disabled={Boolean(progress)}
            >
              Zrušit
            </Button>
            <Button
              type="submit"
              disabled={
                Boolean(progress) || (signing === "request" && !contact?.email)
              }
            >
              {signing === "request" ? (
                <Send aria-hidden="true" />
              ) : (
                <Upload aria-hidden="true" />
              )}
              {progress ||
                (signing !== "request"
                  ? "Nahrát"
                  : signNow
                    ? "Nahrát, podepsat a odeslat"
                    : "Nahrát a odeslat k podpisu")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function EditDocumentDialog({
  document,
  url,
  amendments,
  onClose,
  onDone,
}: {
  document: LeaseDocument | null;
  url: string;
  amendments: Amendment[];
  onClose: () => void;
  onDone: (m: string) => void;
}) {
  const { busy, error, errors, run } = useSubmit(onDone);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!document) return;
    const form = new FormData(event.currentTarget);
    const payload = {
      title: String(form.get("title")).trim(),
      kind: form.get("kind"),
      amendment: form.get("amendment") || null,
    };
    run(async () => {
      const saved = await api<LeaseDocument>(`${url}${document.id}/`, {
        method: "PATCH",
        json: payload,
      });
      return `Dokument ${saved.title} je uložený.`;
    });
  }
  return (
    <Dialog open={document !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form
          key={document?.id}
          onSubmit={submit}
          noValidate
          className="grid gap-4"
        >
          <DialogHeader>
            <DialogTitle>Upravit dokument</DialogTitle>
            <DialogDescription>{document?.original_name}</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field
            label="Název"
            name="title"
            id="document-title"
            defaultValue={document?.title}
            error={errors.title}
          />
          <SelectField
            label="Typ"
            name="kind"
            id="document-edit-kind"
            defaultValue={document?.kind}
            error={errors.kind}
          >
            {DOCUMENT_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {amendments.length > 0 && (
            <SelectField
              label="K dodatku"
              name="amendment"
              id="document-edit-amendment"
              defaultValue={document?.amendment ?? ""}
              error={errors.amendment}
            >
              <option value="">Bez dodatku</option>
              {amendments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                </option>
              ))}
            </SelectField>
          )}
          <DialogFooter>
            <Button type="button" variant="secondary" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Ukládám…" : "Uložit"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function DeleteDocumentDialog({
  document,
  url,
  onClose,
  onDone,
}: {
  document: LeaseDocument | null;
  url: string;
  onClose: () => void;
  onDone: (m: string) => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function remove() {
    if (!document) return;
    setBusy(true);
    setError("");
    try {
      await api(`${url}${document.id}/`, { method: "DELETE" });
      onDone(`Dokument ${document.title} je smazaný.`);
    } catch {
      setError("Dokument se nepodařilo smazat.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={document !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Smazat dokument {document?.title}?</DialogTitle>
          <DialogDescription>
            Soubor se smaže a nepůjde obnovit.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Ponechat</Button>
          </DialogClose>
          <Button
            variant="danger"
            disabled={busy}
            onClick={() => void remove()}
          >
            Smazat dokument
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
