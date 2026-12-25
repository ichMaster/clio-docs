// The same widths as in styles.css.
const PHONE = '(max-width: 720px)';
const WIDE = '(min-width: 1100px)';

export const phone = () => matchMedia(PHONE);

/** Wide enough for comments beside the text. Otherwise they stand under their blocks. */
export const wide = () => matchMedia(WIDE);
