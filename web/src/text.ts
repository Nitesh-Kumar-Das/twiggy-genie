export const plain = (text: string) =>
  text.replace(/\*\*(.+?)\*\*/g, '$1').replace(/^[ \t]*[*-][ \t]+/gm, '• ')
