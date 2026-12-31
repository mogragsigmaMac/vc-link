/** Copy text. Resolves to false when the browser refuses. */
export async function copyText(text: string): Promise<boolean> {
  // The clipboard API needs HTTPS, and internal servers may run on plain HTTP.
  if (navigator.clipboard !== undefined && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      return false;
    }
  }
  const holder = document.createElement("textarea");
  holder.value = text;
  holder.style.position = "fixed";
  holder.style.opacity = "0";
  // Inside the open dialog, because its focus trap would take focus back from the page body.
  (document.querySelector(".ant-modal-content") ?? document.body).append(holder);
  holder.select();
  const copied = document.execCommand("copy");
  holder.remove();
  return copied;
}
