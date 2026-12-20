import { useCallback, useRef, useState } from "react";
import { uploadScore } from "../api";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.bmp,.sol,.solfa,.txt";

export function UploadScreen({ onUploaded }: { onUploaded: (jobId: string) => void }) {
  const [dragging, setDragging] = useState(false);
  const [uploadFraction, setUploadFraction] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    async (file: File) => {
      setError(null);
      setUploadFraction(0);
      try {
        const res = await uploadScore(file, setUploadFraction);
        onUploaded(res.job_id);
      } catch (e) {
        setError((e as Error).message);
        setUploadFraction(null);
      }
    },
    [onUploaded]
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      const file = e.dataTransfer.files?.[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  return (
    <div className="mx-auto max-w-2xl px-4">
      <h2 className="text-[2rem] leading-[1.1] text-slate-900">Upload a song</h2>
      <p className="mt-3 max-w-prose text-slate-600">
        A photo or PDF of the sheet music, or a tonic sol-fa file. Sharp, straight photos read best.
      </p>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={[
          "mt-6 flex flex-col items-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
          dragging ? "border-slate-900 bg-indigo-50" : "border-slate-300 bg-white",
        ].join(" ")}
      >
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={uploadFraction !== null}
          className="btn-primary"
        >
          Choose a file
        </button>
        <p className="mt-3 text-sm text-slate-500">
          On a computer you can also drop the file here.
        </p>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
          }}
        />
      </div>

      {uploadFraction !== null && (
        <div className="mt-6">
          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full rounded-full bg-indigo-500 transition-all"
              style={{ width: `${Math.round(uploadFraction * 100)}%` }}
            />
          </div>
          <p className="mt-2 text-sm text-slate-600" role="status">
            Uploading, {Math.round(uploadFraction * 100)}%
          </p>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}
