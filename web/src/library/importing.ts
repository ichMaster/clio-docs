const MAX_NAME = 200;
const MAX_TEXT = 5_000_000;

/** The name of a document for a file: `Notes.md` becomes "Notes". */
export function nameOfFile(file: string): string {
  return (
    file
      .replace(/\.(md|markdown)$/i, '')
      .trim()
      .slice(0, MAX_NAME) || 'Untitled'
  );
}

/** The name for pasted text: its first heading, or its first line. */
export function nameOfText(text: string): string {
  const heading = /^ {0,3}#{1,6}[ \t]+(.+?)[ \t#]*$/m.exec(text)?.[1];
  const line = /\S.*/.exec(text)?.[0].trim();
  return (heading ?? line ?? '').slice(0, 80).trim() || 'Untitled';
}

/**
 * The text of a file, exactly as it is, with its byte order mark and line ends. Throws the reason
 * for a file that cannot become a document.
 */
export async function readMarkdown(file: File): Promise<string> {
  const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
  let text: string;
  try {
    text = decoder.decode(await file.arrayBuffer());
  } catch {
    throw new Error('it is not a UTF-8 text file');
  }
  if (text.length > MAX_TEXT) throw new Error('it has more than 5 million characters');
  return text;
}
