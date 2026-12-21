import { NextResponse } from "next/server";
import { prisma, type Prisma, PublicUpsertDatasetRequestSchema } from "@traceroot/core";
import { requireEvalApiKeyProject } from "@/lib/eval/auth";
import { LoneSurrogateError, rejectLoneSurrogate } from "@/lib/eval/canonical";
import { listDatasetsPage } from "@/lib/eval/dataset-read";
import { isPrismaKnownError } from "@/lib/eval/prisma-errors";
import { evalReadResponse } from "@/lib/eval/read-result";

// GET /api/public/datasets?limit=&cursor=&name= — list datasets (A1). Cursor is an
// opaque dataset id; results are newest-first with a null next_cursor at the end. The
// read itself is shared with the internal route (`listDatasetsPage`).
export async function GET(request: Request) {
  const auth = await requireEvalApiKeyProject(request);
  if (auth.error) return auth.error;
  const url = new URL(request.url);
  return evalReadResponse(
    await listDatasetsPage({
      projectId: auth.projectId,
      limit: url.searchParams.get("limit"),
      cursor: url.searchParams.get("cursor"),
      name: url.searchParams.get("name"),
    }),
  );
}

// POST /api/public/datasets — upsert a dataset by its client-generated id (A2).
// Idempotent within the project: re-sending the same dataset_id returns the
// existing dataset (200) without creating a duplicate; a version is never created
// here (see .../versions).
//
// The client id is stored in `clientDatasetId`, unique per project — NOT as the
// primary key. As a global PK one tenant could POST a handful of plausible names
// ("prod-eval", "golden-set") and permanently block every other tenant from
// creating them. Scoped to the project, two tenants can each own "prod-eval" and
// neither can observe the other's.
export async function POST(request: Request) {
  const auth = await requireEvalApiKeyProject(request);
  if (auth.error) return auth.error;
  const { projectId } = auth;

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }
  const parsed = PublicUpsertDatasetRequestSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: parsed.error.issues[0].message }, { status: 400 });
  }
  const c = parsed.data;
  try {
    rejectLoneSurrogate(c.dataset_id);
    rejectLoneSurrogate(c.name);
    if (c.key !== undefined) rejectLoneSurrogate(c.key);
  } catch (err) {
    if (err instanceof LoneSurrogateError) {
      return NextResponse.json({ error: err.message }, { status: 400 });
    }
    throw err;
  }

  const idWhere = { projectId, clientDatasetId: c.dataset_id };
  const select = {
    id: true,
    name: true,
    description: true,
    currentVersionId: true,
    key: true,
  };
  // The dataset key is echoed back to the SDK (see PublicUpsertDatasetRequestSchema).
  const respond = (
    d: {
      name: string;
      description: string | null;
      currentVersionId: string | null;
      key: string | null;
    },
    status: number,
  ) =>
    NextResponse.json(
      {
        dataset_id: c.dataset_id,
        name: d.name,
        description: d.description,
        current_dataset_version_id: d.currentVersionId,
        key: d.key,
      },
      { status },
    );

  const where = { projectId_clientDatasetId: idWhere };
  let existing = await prisma.dataset.findUnique({ where, select });
  if (!existing) {
    // A pulled legacy UI dataset uses its row id as dataset_id. A new row
    // with that client id would shadow the original on the next publish.
    const legacy = await prisma.dataset.findFirst({
      where: { id: c.dataset_id, projectId, clientDatasetId: null },
      select,
    });
    if (legacy) return respond(legacy, 200);

    try {
      const created = await prisma.dataset.create({
        data: {
          ...idWhere,
          name: c.name,
          description: c.description ?? null,
          key: c.key ?? null,
          metadata: (c.metadata ?? undefined) as Prisma.InputJsonValue | undefined,
        },
        select,
      });
      return respond(created, 201);
    } catch (err) {
      // A concurrent create may have omitted the key. Apply the same backfill below.
      if (!isPrismaKnownError(err, "P2002")) throw err;
      existing = await prisma.dataset.findUnique({ where, select });
      if (!existing) throw err;
    }
  }

  if (existing.key != null || c.key == null) return respond(existing, 200);

  // Only the first writer may fill a missing key: this is the pre-image of case ids.
  try {
    const patched = await prisma.dataset.update({
      where: { ...where, key: null },
      data: { key: c.key },
      select,
    });
    return respond(patched, 200);
  } catch (err) {
    if (!isPrismaKnownError(err, "P2025")) throw err;
    const raced = await prisma.dataset.findUnique({ where, select });
    if (!raced) return NextResponse.json({ error: "Dataset not found" }, { status: 404 });
    return respond(raced, 200);
  }
}
