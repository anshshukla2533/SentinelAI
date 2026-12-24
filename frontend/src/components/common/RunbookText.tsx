const LINK = /(https?:\/\/[^\s<>"')\]]+)/;
const STEP = /^\s*[-*] \[[ xX]?\]\s+(?=\S)/;

/** Plain text with working links. Steps can be left out where they are shown as checkboxes. */
export function RunbookText({ text, withoutSteps }: { text: string; withoutSteps?: boolean }) {
  const shown = withoutSteps ? text.split('\n').filter((line) => !STEP.test(line)).join('\n').trim() : text.split('\n').map((line) => line.replace(STEP, '\u2610 ')).join('\n');
  if (!shown) return null;
  return (
    <p className="max-w-[75ch] whitespace-pre-wrap break-words text-sm leading-6">
      {shown.split(LINK).map((part, index) => (index % 2 ? <a key={index} href={part} target="_blank" rel="noreferrer" className="link">{part}</a> : part))}
    </p>
  );
}
