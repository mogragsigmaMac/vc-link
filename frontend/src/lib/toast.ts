import { message } from "ant-design-vue";

export const toast = {
  success: (text: string): void => void message.success(text),
  error: (text: string): void => void message.error(text, 5),
  info: (text: string): void => void message.info(text),
};
