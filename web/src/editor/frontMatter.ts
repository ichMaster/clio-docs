import { $remark } from '@milkdown/kit/utils';
import type { Root } from 'mdast';
import type { Processor } from 'unified';

const FRONT_MATTER =
  /^\ufeff?---[ \t]*(?:\r\n|\n|\r)(?:.*(?:\r\n|\n|\r))*?---[ \t]*(?:\r\n|\n|\r|$)/;

/**
 * Read front matter only where there is some. Must come after the plugin of Milkdown.
 *
 * remark-frontmatter looks for its end in every text that starts with a `---` line. When there is
 * none, it takes the rest of the text for paragraphs: lists, quotes and footnotes are lost.
 */
export function onlyRealFrontMatter(this: Processor): void {
  const data = this.data();
  const parse = this.parser as unknown as (text: string, file: unknown) => Root;
  this.parser = (text, file) => {
    const all = data.micromarkExtensions;
    if (!FRONT_MATTER.test(text)) {
      data.micromarkExtensions = all?.filter((extension) => !readsFrontMatter(extension));
    }
    try {
      return parse(text, file);
    } finally {
      data.micromarkExtensions = all;
    }
  };
}

/** Only this extension of Markdown has a rule for lines that start with a dash. */
const readsFrontMatter = (extension: object) => 45 in ((extension as { flow?: object }).flow ?? {});

export const frontMatterCheck = $remark('frontMatterCheck', () => onlyRealFrontMatter);
