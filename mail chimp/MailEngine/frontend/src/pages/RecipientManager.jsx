import React, { useState, useEffect } from 'react';
import {
    Box, Typography, Button, List, ListItem, ListItemText, IconButton, Modal,
    TextField, CircularProgress, Alert, Paper, Table, TableBody, TableCell,
    TableContainer, TableHead, TableRow, Select, MenuItem, FormControl, InputLabel,
    Dialog, DialogActions, DialogContent, DialogTitle, Stepper, Step, StepLabel
} from '@mui/material';
import { apiClient } from '../api/client';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';

const modalStyle = {
    position: 'absolute',
    top: '50%',
    left: '50%',
    transform: 'translate(-50%, -50%)',
    width: '80%',
    maxWidth: '600px',
    bgcolor: 'background.paper',
    border: '2px solid #000',
    boxShadow: 24,
    p: 4,
};

// Main Component
export default function RecipientManager() {
    const [view, setView] = useState('tags'); // 'tags' or 'recipients'
    const [selectedTag, setSelectedTag] = useState(null);
    const [tags, setTags] = useState([]);
    const [recipients, setRecipients] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    // State for modals
    const [uploadModalOpen, setUploadModalOpen] = useState(false);
    const [editModalOpen, setEditModalOpen] = useState(false);
    const [recipientToEdit, setRecipientToEdit] = useState(null);

    const fetchTags = async () => {
        setLoading(true);
        try {
            const tagsData = await apiClient.get('/tags');
            setTags(tagsData);
            setError('');
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to fetch recipient tags.');
        } finally {
            setLoading(false);
        }
    };

    const fetchRecipients = async (tagName) => {
        setLoading(true);
        try {
            const recipientsData = await apiClient.get(`/tags/${tagName}/recipients`);
            setRecipients(recipientsData);
            setError('');
        } catch (err) {
            setError(err.response?.data?.detail || `Failed to fetch recipients for tag: ${tagName}.`);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        if (view === 'tags') {
            fetchTags();
        } else if (view === 'recipients' && selectedTag) {
            fetchRecipients(selectedTag);
        }
    }, [view, selectedTag]);

    const handleViewRecipients = (tagName) => {
        setSelectedTag(tagName);
        setView('recipients');
    };

    const handleBackToTags = () => {
        setSelectedTag(null);
        setRecipients([]);
        setView('tags');
        fetchTags(); // Refresh tags list
    };

    const handleDeleteTag = async (tagName) => {
        if (window.confirm(`Are you sure you want to delete the tag "${tagName}" and all its recipients? This action cannot be undone.`)) {
            try {
                await apiClient.delete(`/tags/${tagName}`);
                setSuccess(`Tag "${tagName}" deleted successfully.`);
                fetchTags();
            } catch (err) {
                setError(err.response?.data?.detail || 'Failed to delete tag.');
            }
        }
    };

    const handleOpenEditModal = (recipient) => {
        setRecipientToEdit(recipient);
        setEditModalOpen(true);
    };

    const handleCloseEditModal = () => {
        setEditModalOpen(false);
        setRecipientToEdit(null);
    };

    const handleUpdateRecipient = async (updatedRecipient) => {
        try {
            await apiClient.put(`/recipients/${updatedRecipient.id}`, updatedRecipient);
            setSuccess('Recipient updated successfully.');
            handleCloseEditModal();
            fetchRecipients(selectedTag); // Refresh recipient list
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to update recipient.');
            return Promise.reject(err); // To keep modal open on error
        }
    };

    return (
        <Box sx={{ p: 2 }}>
            {view === 'tags' ? (
                <TagListView
                    tags={tags}
                    loading={loading}
                    error={error}
                    success={success}
                    onViewRecipients={handleViewRecipients}
                    onDeleteTag={handleDeleteTag}
                    onUpload={() => setUploadModalOpen(true)}
                />
            ) : (
                <RecipientListView
                    tagName={selectedTag}
                    recipients={recipients}
                    loading={loading}
                    error={error}
                    onBack={handleBackToTags}
                    onEditRecipient={handleOpenEditModal}
                />
            )}

            <UploadRecipientModal
                open={uploadModalOpen}
                onClose={() => setUploadModalOpen(false)}
                onComplete={() => {
                    setUploadModalOpen(false);
                    fetchTags();
                }}
            />

            {recipientToEdit && (
                <EditRecipientModal
                    open={editModalOpen}
                    onClose={handleCloseEditModal}
                    recipient={recipientToEdit}
                    onSave={handleUpdateRecipient}
                />
            )}
        </Box>
    );
}

// Sub-component for Tag List View
function TagListView({ tags, loading, error, success, onViewRecipients, onDeleteTag, onUpload }) {
    return (
        <>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
                <Typography variant="h5">Recipient Groups (Tags)</Typography>
                <Button variant="contained" startIcon={<CloudUploadIcon />} onClick={onUpload}>
                    Upload Recipients
                </Button>
            </Box>

            {success && <Alert severity="success" sx={{ mb: 2 }}>{success}</Alert>}
            {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

            {loading ? (
                <CircularProgress />
            ) : tags.length === 0 ? (
                <Typography>No recipient groups found. Upload a CSV to create one.</Typography>
            ) : (
                <List>
                    {tags.map((tag) => (
                        <Paper key={tag.tag} sx={{ mb: 1 }}>
                            <ListItem
                                secondaryAction={
                                    <>
                                        <Button variant="outlined" sx={{ mr: 1 }} onClick={() => onViewRecipients(tag.tag)}>
                                            View
                                        </Button>
                                        <IconButton edge="end" aria-label="delete" onClick={() => onDeleteTag(tag.tag)}>
                                            <DeleteIcon />
                                        </IconButton>
                                    </>
                                }
                            >
                                <ListItemText primary={tag.tag} secondary={`${tag.count} recipients`} />
                            </ListItem>
                        </Paper>
                    ))}
                </List>
            )}
        </>
    );
}

// Sub-component for Recipient List View
function RecipientListView({ tagName, recipients, loading, error, onBack, onEditRecipient }) {
    return (
        <>
            <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                <IconButton onClick={onBack} sx={{ mr: 1 }}>
                    <ArrowBackIcon />
                </IconButton>
                <Typography variant="h5">Recipients in: {tagName}</Typography>
            </Box>

            {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

            {loading ? (
                <CircularProgress />
            ) : (
                <TableContainer component={Paper}>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableCell>Email</TableCell>
                                <TableCell>First Name</TableCell>
                                <TableCell>Company</TableCell>
                                <TableCell>Title</TableCell>
                                <TableCell>Actions</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {recipients.map((recipient) => (
                                <TableRow key={recipient.id}>
                                    <TableCell>{recipient.email}</TableCell>
                                    <TableCell>{recipient.first_name}</TableCell>
                                    <TableCell>{recipient.company}</TableCell>
                                    <TableCell>{recipient.title || 'N/A'}</TableCell>
                                    <TableCell>
                                        <IconButton onClick={() => onEditRecipient(recipient)}>
                                            <EditIcon />
                                        </IconButton>
                                    </TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                </TableContainer>
            )}
        </>
    );
}

// Sub-component for Upload Modal
function UploadRecipientModal({ open, onClose, onComplete }) {
    const [activeStep, setActiveStep] = useState(0);
    const [file, setFile] = useState(null);
    const [tag, setTag] = useState('');
    const [analysis, setAnalysis] = useState(null);
    const [mappings, setMappings] = useState({});
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState('');
    const [uploadResult, setUploadResult] = useState(null);

    const handleReset = () => {
        setActiveStep(0);
        setFile(null);
        setTag('');
        setAnalysis(null);
        setMappings({});
        setIsSubmitting(false);
        setError('');
        setUploadResult(null);
    };

    const handleClose = () => {
        handleReset();
        onClose();
    };

    const handleAnalyze = async () => {
        if (!file || !tag) {
            setError('Please select a file and enter a tag name.');
            return;
        }
        setIsSubmitting(true);
        setError('');
        const formData = new FormData();
        formData.append('file', file);
        try {
            const analysisData = await apiClient.post('/upload/recipients/analyze', formData);
            setAnalysis(analysisData);
            // Initialize mappings from suggestions
            const initialMappings = analysisData.columns.reduce((acc, col) => {
                acc[col.column_name] = col.mapped_to || 'ignore';
                return acc;
            }, {});
            setMappings(initialMappings);
            setActiveStep(1);
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to analyze file.');
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleProcess = async () => {
        const mappedValues = Object.values(mappings);
        if (!mappedValues.includes('email') || !mappedValues.includes('first_name') || !mappedValues.includes('company')) {
            setError('Mandatory fields (email, first_name, company) must be mapped.');
            return;
        }
        setIsSubmitting(true);
        setError('');
        try {
            const resultData = await apiClient.post('/upload/recipients/process', {
                file_id: analysis.file_id,
                tag: tag,
                mappings: mappings,
            });
            setUploadResult(resultData);
            setActiveStep(2);
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to process file.');
        } finally {
            setIsSubmitting(false);
        }
    };

    const steps = ['Upload File', 'Map Columns', 'Summary'];

    return (
        <Dialog open={open} onClose={handleClose} fullWidth maxWidth="md">
            <DialogTitle>Upload New Recipient Group</DialogTitle>
            <DialogContent>
                <Stepper activeStep={activeStep} sx={{ mb: 3 }}>
                    {steps.map(label => (
                        <Step key={label}>
                            <StepLabel>{label}</StepLabel>
                        </Step>
                    ))}
                </Stepper>
                {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

                {activeStep === 0 && (
                    <Box>
                        <TextField
                            label="Recipient Tag Name"
                            value={tag}
                            onChange={(e) => setTag(e.target.value)}
                            fullWidth
                            margin="normal"
                            required
                        />
                        <Button
                            variant="contained"
                            component="label"
                            fullWidth
                        >
                            Select CSV/XLSX File
                            <input
                                type="file"
                                hidden
                                accept=".csv, .xlsx, .txt"
                                onChange={(e) => setFile(e.target.files[0])}
                            />
                        </Button>
                        {file && <Typography sx={{ mt: 1 }}>Selected: {file.name}</Typography>}
                    </Box>
                )}

                {activeStep === 1 && analysis && (
                    <Box>
                        <Typography variant="h6">Map CSV Columns to Application Fields</Typography>
                        <Typography variant="body2" color="text.secondary" sx={{mb: 2}}>
                            Ensure 'email', 'first_name', and 'company' are mapped.
                        </Typography>
                        {analysis.columns.map(col => (
                            <FormControl fullWidth margin="normal" key={col.column_name}>
                                <InputLabel>{col.column_name}</InputLabel>
                                <Select
                                    value={mappings[col.column_name] || 'ignore'}
                                    label={col.column_name}
                                    onChange={(e) => setMappings(prev => ({ ...prev, [col.column_name]: e.target.value }))}
                                >
                                    {analysis.app_fields.map(field => (
                                        <MenuItem key={field} value={field}>{field}</MenuItem>
                                    ))}
                                </Select>
                            </FormControl>
                        ))}
                    </Box>
                )}

                {activeStep === 2 && uploadResult && (
                    <Box>
                        <Typography variant="h6">Import Summary</Typography>
                        <Alert severity="success">
                            <p>New Recipients Added: {uploadResult.inserted}</p>
                            <p>Duplicates Skipped: {uploadResult.duplicates_skipped}</p>
                            <p>Invalid Rows Skipped: {uploadResult.invalid_skipped}</p>
                        </Alert>
                    </Box>
                )}
            </DialogContent>
            <DialogActions>
                <Button onClick={handleClose}>Cancel</Button>
                {activeStep === 0 && (
                    <Button onClick={handleAnalyze} variant="contained" disabled={isSubmitting}>
                        {isSubmitting ? <CircularProgress size={24} /> : 'Analyze'}
                    </Button>
                )}
                {activeStep === 1 && (
                    <Button onClick={handleProcess} variant="contained" disabled={isSubmitting}>
                        {isSubmitting ? <CircularProgress size={24} /> : 'Process Import'}
                    </Button>
                )}
                {activeStep === 2 && (
                    <Button onClick={() => { handleClose(); onComplete(); }} variant="contained">
                        Finish
                    </Button>
                )}
            </DialogActions>
        </Dialog>
    );
}

// Sub-component for Edit Recipient Modal
function EditRecipientModal({ open, onClose, recipient, onSave }) {
    const [formData, setFormData] = useState(recipient);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState('');

    useEffect(() => {
        setFormData(recipient);
    }, [recipient]);

    const handleChange = (e) => {
        const { name, value } = e.target;
        setFormData(prev => ({ ...prev, [name]: value }));
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setIsSubmitting(true);
        setError('');
        try {
            await onSave(formData);
        } catch (err) {
            setError(err.response?.data?.detail || 'An error occurred.');
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <Modal open={open} onClose={onClose}>
            <Box sx={modalStyle} component="form" onSubmit={handleSubmit}>
                <Typography variant="h6">Edit Recipient: {recipient.email}</Typography>
                {error && <Alert severity="error" sx={{ mt: 2 }}>{error}</Alert>}
                <TextField margin="normal" fullWidth label="First Name" name="first_name" value={formData.first_name || ''} onChange={handleChange} />
                <TextField margin="normal" fullWidth label="Last Name" name="last_name" value={formData.last_name || ''} onChange={handleChange} />
                <TextField margin="normal" fullWidth label="Company" name="company" value={formData.company || ''} onChange={handleChange} />
                <TextField margin="normal" fullWidth label="Title" name="title" value={formData.title || ''} onChange={handleChange} />
                <TextField margin="normal" fullWidth label="Location" name="location" value={formData.location || ''} onChange={handleChange} />
                <TextField margin="normal" fullWidth label="Use Case" name="usecase" value={formData.usecase || ''} onChange={handleChange} />
                <Box sx={{ mt: 2, display: 'flex', justifyContent: 'flex-end' }}>
                    <Button onClick={onClose} sx={{ mr: 1 }}>Cancel</Button>
                    <Button type="submit" variant="contained" disabled={isSubmitting}>
                        {isSubmitting ? <CircularProgress size={24} /> : 'Save Changes'}
                    </Button>
                </Box>
            </Box>
        </Modal>
    );
}