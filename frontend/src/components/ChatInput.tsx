import { useState, useRef, useCallback, KeyboardEvent } from 'react';
import { Send, Paperclip, X, FileSpreadsheet, Loader2 } from 'lucide-react';

interface ChatInputProps {
  onSendMessage: (message: string, file?: File) => void;
  isLoading: boolean;
  disabled?: boolean;
}

export function ChatInput({ onSendMessage, isLoading, disabled }: ChatInputProps) {
  const [message, setMessage] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSubmit = useCallback(() => {
    if ((!message.trim() && !selectedFile) || isLoading || disabled) return;

    onSendMessage(message, selectedFile || undefined);
    setMessage('');
    setSelectedFile(null);

    // Reset textarea height
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  }, [message, selectedFile, isLoading, disabled, onSendMessage]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      // Validate file type
      const allowedTypes = ['.csv', '.json', '.xlsx', '.parquet'];
      const extension = '.' + file.name.split('.').pop()?.toLowerCase();

      if (allowedTypes.includes(extension)) {
        setSelectedFile(file);
      } else {
        alert(`Unsupported file type. Please use: ${allowedTypes.join(', ')}`);
      }
    }
    // Reset input
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const removeFile = () => {
    setSelectedFile(null);
  };

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setMessage(e.target.value);

    // Auto-resize textarea
    const textarea = e.target;
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
  };

  return (
    <div className="border-t border-dark-700 bg-dark-900 p-4">
      {/* Selected file display */}
      {selectedFile && (
        <div className="mb-3 flex items-center gap-2 bg-dark-800 rounded-lg px-3 py-2 w-fit">
          <FileSpreadsheet size={18} className="text-primary-400" />
          <span className="text-sm text-gray-300">{selectedFile.name}</span>
          <span className="text-xs text-gray-500">
            ({(selectedFile.size / 1024).toFixed(1)} KB)
          </span>
          <button
            onClick={removeFile}
            className="ml-1 p-1 hover:bg-dark-700 rounded transition-colors"
          >
            <X size={14} className="text-gray-400" />
          </button>
        </div>
      )}

      <div className="flex items-end gap-3">
        {/* File upload button */}
        <button
          onClick={() => fileInputRef.current?.click()}
          disabled={isLoading || disabled}
          className="p-3 bg-dark-800 hover:bg-dark-700 rounded-xl transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          title="Attach CSV, JSON, or Excel file"
        >
          <Paperclip size={20} className="text-gray-400" />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.json,.xlsx,.parquet"
          onChange={handleFileSelect}
          className="hidden"
        />

        {/* Message input */}
        <div className="flex-1 relative">
          <textarea
            ref={textareaRef}
            value={message}
            onChange={handleTextareaChange}
            onKeyDown={handleKeyDown}
            placeholder={selectedFile
              ? "Describe what you'd like to analyze..."
              : "Ask me to analyze data, create visualizations, or train ML models..."
            }
            disabled={isLoading || disabled}
            rows={1}
            className="input resize-none pr-12 min-h-[48px] max-h-[200px]"
          />
        </div>

        {/* Send button */}
        <button
          onClick={handleSubmit}
          disabled={(!message.trim() && !selectedFile) || isLoading || disabled}
          className="p-3 bg-primary-600 hover:bg-primary-700 rounded-xl transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          title="Send message"
        >
          {isLoading ? (
            <Loader2 size={20} className="text-white animate-spin" />
          ) : (
            <Send size={20} className="text-white" />
          )}
        </button>
      </div>

      <p className="text-xs text-gray-500 mt-2 text-center">
        Press Enter to send, Shift+Enter for new line. Attach CSV files for analysis.
      </p>
    </div>
  );
}
