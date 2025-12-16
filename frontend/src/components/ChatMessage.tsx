import { memo } from 'react';
import ReactMarkdown from 'react-markdown';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { User, Bot, AlertTriangle, Copy, Check } from 'lucide-react';
import { useState } from 'react';
import type { Message } from '../types';
import { VegaChart } from './VegaChart';

interface ChatMessageProps {
  message: Message;
}

export const ChatMessage = memo(function ChatMessage({ message }: ChatMessageProps) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === 'user';
  const isLoading = message.isLoading;

  const copyToClipboard = async (text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (isLoading) {
    return (
      <div className="flex gap-3 py-4">
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary-600/20 flex items-center justify-center">
          <Bot size={18} className="text-primary-400" />
        </div>
        <div className="flex-1">
          <div className="typing-indicator mt-3">
            <span></span>
            <span></span>
            <span></span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={`flex gap-3 py-4 ${isUser ? 'flex-row-reverse' : ''}`}>
      <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
        isUser ? 'bg-primary-600' : 'bg-primary-600/20'
      }`}>
        {isUser ? (
          <User size={18} className="text-white" />
        ) : (
          <Bot size={18} className="text-primary-400" />
        )}
      </div>

      <div className={`flex-1 ${isUser ? 'flex flex-col items-end' : ''}`}>
        {message.piiDetected && (
          <div className="flex items-center gap-2 text-amber-400 text-xs mb-2">
            <AlertTriangle size={14} />
            <span>PII detected and redacted</span>
          </div>
        )}

        <div className={`chat-bubble ${isUser ? 'chat-bubble-user' : 'chat-bubble-assistant'}`}>
          <div className="markdown-content">
            <ReactMarkdown
              components={{
                code({ node, className, children, ...props }) {
                  const match = /language-(\w+)/.exec(className || '');
                  const codeString = String(children).replace(/\n$/, '');

                  if (match) {
                    return (
                      <div className="relative group my-2">
                        <button
                          onClick={() => copyToClipboard(codeString)}
                          className="absolute top-2 right-2 p-1.5 bg-dark-600 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                          title="Copy code"
                        >
                          {copied ? (
                            <Check size={14} className="text-green-400" />
                          ) : (
                            <Copy size={14} className="text-gray-400" />
                          )}
                        </button>
                        <SyntaxHighlighter
                          style={oneDark as Record<string, React.CSSProperties>}
                          language={match[1]}
                          PreTag="div"
                          customStyle={{
                            margin: 0,
                            borderRadius: '0.5rem',
                            fontSize: '0.875rem',
                          }}
                        >
                          {codeString}
                        </SyntaxHighlighter>
                      </div>
                    );
                  }

                  return (
                    <code className={className} {...props}>
                      {children}
                    </code>
                  );
                },
                img({ src, alt }) {
                  // Handle base64 images
                  if (src?.startsWith('data:') || src?.length && src.length > 100) {
                    const imgSrc = src.startsWith('data:') ? src : `data:image/png;base64,${src}`;
                    return (
                      <img
                        src={imgSrc}
                        alt={alt || 'Generated image'}
                        className="max-w-full rounded-lg my-2"
                      />
                    );
                  }
                  return <img src={src} alt={alt} className="max-w-full rounded-lg my-2" />;
                },
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        </div>

        {/* Render Vega charts */}
        {message.charts && message.charts.length > 0 && (
          <div className="mt-3 space-y-3 w-full max-w-2xl">
            {message.charts.map((chart) => (
              <VegaChart
                key={chart.id}
                spec={chart.spec}
                title={chart.title}
                className="bg-dark-800 rounded-lg p-3"
              />
            ))}
          </div>
        )}

        <span className="text-xs text-gray-500 mt-1">
          {message.timestamp.toLocaleTimeString()}
        </span>
      </div>
    </div>
  );
});
