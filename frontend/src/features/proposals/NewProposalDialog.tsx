import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { z } from "zod";

import { Button, Dialog, DialogActions, Field, Input, Notice } from "../../components";
import { useCreateProposal } from "./api";

const schema = z.object({
  name: z.string().trim().min(1, "Enter a proposal name").max(300),
  client_name: z.string().trim().max(300).optional(),
  submission_date: z.string().optional(),
});
type FormValues = z.infer<typeof schema>;

export function NewProposalDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const create = useCreateProposal();
  const navigate = useNavigate();
  const { register, handleSubmit, reset, formState: { errors } } = useForm<FormValues>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (v) => {
    const p = await create.mutateAsync({
      name: v.name,
      client_name: v.client_name || null,
      submission_date: v.submission_date || null,
    });
    reset();
    onOpenChange(false);
    navigate(`/proposals/${p.id}`);
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New proposal"
      description="Client and submission date are optional; extraction fills or checks them later.">
      <form onSubmit={onSubmit} noValidate>
        <Field label="Proposal name" htmlFor="p-name" error={errors.name?.message}>
          <Input id="p-name" autoFocus aria-invalid={!!errors.name} {...register("name")} />
        </Field>
        <Field label="Client name (optional)" htmlFor="p-client">
          <Input id="p-client" {...register("client_name")} />
        </Field>
        <Field label="Submission date (optional)" htmlFor="p-date">
          <Input id="p-date" type="date" {...register("submission_date")} />
        </Field>
        {create.error && <Notice tone="danger">{create.error.message}</Notice>}
        <DialogActions>
          <Button onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={create.isPending}>
            {create.isPending ? "Creating…" : "Create proposal"}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
