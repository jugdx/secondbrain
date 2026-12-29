import { useState } from "react";
import { Checkbox, Field, Input, Select, TextArea } from "@brain/ui";
import { Showcase } from "../Showcase";

export function FormShowcase() {
  const [sure, setSure] = useState(false);
  return (
    <Showcase
      id="form"
      title="Form fields"
      description="Field adds the label; Input, Select, TextArea and Checkbox share the same base."
    >
      <div className="grid max-w-xl gap-4">
        <Field label="Title" htmlFor="ds-title" hint="100 characters at most.">
          <Input id="ds-title" defaultValue="Noé joue à un jeu de pirates" />
        </Field>
        <Field label="Status" htmlFor="ds-status">
          <Select
            id="ds-status"
            options={[
              { value: "open", label: "Still open" },
              { value: "resolved", label: "Settled" },
            ]}
          />
        </Field>
        <Field label="Note" htmlFor="ds-note">
          <TextArea
            id="ds-note"
            prose
            defaultValue="Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions."
          />
        </Field>
        <Checkbox label="I am not sure about the date" checked={sure} onChange={(e) => setSure(e.target.checked)} />
      </div>
    </Showcase>
  );
}
