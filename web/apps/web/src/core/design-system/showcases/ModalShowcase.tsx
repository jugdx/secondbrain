import { useState } from "react";
import { Button, Modal } from "@brain/ui";
import { Showcase } from "../Showcase";

export function ModalShowcase() {
  const [open, setOpen] = useState(false);
  return (
    <Showcase
      id="modal"
      title="Modal"
      description="Built on <dialog>: focus trap, Escape and backdrop handled by the browser."
    >
      <Button variant="secondary" onClick={() => setOpen(true)}>
        Open
      </Button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="New note"
        description="Write as you think."
        actions={
          <>
            <Button variant="quiet" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => setOpen(false)}>Analyse</Button>
          </>
        }
      >
        <p className="text-muted">Content of the window.</p>
      </Modal>
    </Showcase>
  );
}
