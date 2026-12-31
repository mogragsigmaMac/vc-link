import MarkdownIt from "markdown-it";

// Raw HTML stays off: the text comes from every project member and their agents.
const markdown = new MarkdownIt({ html: false, linkify: true, breaks: true });

markdown.renderer.rules.link_open = (tokens, index, options, _env, self) => {
  tokens[index]?.attrSet("target", "_blank");
  tokens[index]?.attrSet("rel", "noopener noreferrer");
  return self.renderToken(tokens, index, options);
};

export const renderMarkdown = (source: string): string => markdown.render(source);
