import { Button, Spinner, useToast } from "@brain/ui";
import { Showcase } from "../Showcase";

export function ToastShowcase() {
  const { toast } = useToast();
  return (
    <Showcase
      id="toast"
      title="Toast and Spinner"
      description="A short message after an action; the spinner goes with a wait."
    >
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={() => toast("Note added to the network.", "success")}>
          Success
        </Button>
        <Button variant="secondary" onClick={() => toast("The server is not answering.", "error")}>
          Error
        </Button>
        <Button variant="secondary" onClick={() => toast("Searching…")}>
          Info
        </Button>
        <Spinner />
      </div>
    </Showcase>
  );
}
